"""SSRF-hardened web page importer with DNS-rebinding defense, streaming limits & HTML cleanup.

Security guarantees:
1. Allows ONLY `http://` (port 80) and `https://` (port 443), rejecting embedded credentials.
2. Resolves DNS once per hop and requires `ip.is_global and not ip.is_multicast` on EVERY
   resolved IPv4/IPv6 address (after unwrapping IPv4-mapped IPv6 addresses like `::ffff:127.0.0.1`).
3. Eliminates DNS rebinding by connecting directly to the validated IP while preserving the
   original hostname in the `Host` header and TLS `sni_hostname` extension.
4. Disables automatic redirects and manually re-validates every redirect hop (max 5 hops).
5. Streams decompressed bytes with a strict 2 MB cap and a single total wall-clock deadline.
6. Rejects empty/JS-only SPA pages with a clear "No readable text found" error instead of
   indexing blank HTML shells.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

DEFAULT_MAX_BYTES = 2 * 1024 * 1024  # 2 MB decompressed limit
DEFAULT_TOTAL_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_REDIRECTS = 5
MIN_READABLE_CHARS = 80

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_ALLOWED_CONTENT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
_SKIP_TAGS = frozenset(
    {"script", "style", "noscript", "svg", "template", "iframe", "canvas", "nav", "footer", "aside"}
)
_BLOCK_TAGS = frozenset(
    {"p", "div", "section", "article", "main", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br", "blockquote", "pre"}
)


class URLImportError(ValueError):
    """Raised when a URL fails SSRF validation, size/time limits, or readable-text checks."""


@dataclass(frozen=True)
class ValidatedTarget:
    normalized_url: str
    scheme: str
    hostname: str
    port: int
    pinned_ip: str
    path_and_query: str


@dataclass(frozen=True)
class ImportedWebPage:
    source_url: str
    title: str
    markdown_content: str
    text_length: int


def _validate_ip_address(raw_ip: str) -> str:
    """Validate that an IP address is globally routable and non-multicast."""
    try:
        ip = ipaddress.ip_address(raw_ip)
    except ValueError as exc:
        raise URLImportError(f"Invalid resolved IP address: {raw_ip}") from exc

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if ip.is_multicast or not ip.is_global:
        raise URLImportError(
            f"Blocked non-public network address ({raw_ip}). Only public internet URLs are allowed."
        )
    return str(ip)


def validate_url_and_resolve(
    raw_url: str,
    *,
    resolver: Callable[..., list[tuple]] = socket.getaddrinfo,
) -> ValidatedTarget:
    """Parse, enforce scheme/port/no-credentials rules, resolve DNS once, and validate all IPs."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise URLImportError("Please provide a valid URL.")

    parsed = urlsplit(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise URLImportError("Only http:// and https:// URLs are allowed.")

    if parsed.username is not None or parsed.password is not None:
        raise URLImportError("URLs containing embedded usernames or passwords are not allowed.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise URLImportError("URL is missing a valid hostname.")

    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise URLImportError("URL contains an invalid port.") from exc

    default_port = 443 if scheme == "https" else 80
    port = explicit_port if explicit_port is not None else default_port
    if port not in {80, 443} or (scheme == "http" and port != 80) or (scheme == "https" and port != 443):
        raise URLImportError("Only standard HTTP (80) and HTTPS (443) ports are allowed.")

    # Direct IP literal check before DNS resolution
    parsed_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        parsed_literal = ipaddress.ip_address(hostname)
    except ValueError:
        parsed_literal = None

    validated_ips: list[str] = []
    if parsed_literal is not None:
        validated_ips.append(_validate_ip_address(hostname))
    else:
        try:
            infos = resolver(hostname, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise URLImportError(f"Could not resolve hostname '{hostname}'.") from exc
        if not infos:
            raise URLImportError(f"Hostname '{hostname}' did not resolve to any IP address.")

        for info in infos:
            sockaddr = info[4]
            if not sockaddr:
                continue
            resolved_ip = str(sockaddr[0])
            validated_ips.append(_validate_ip_address(resolved_ip))

    if not validated_ips:
        raise URLImportError(f"No valid public IP addresses found for '{hostname}'.")

    # Prefer validated IPv4 first so IPv4-only containers (e.g. Render) connect reliably on dual-stack hosts
    ipv4_first = [ip for ip in validated_ips if ":" not in ip] + [
        ip for ip in validated_ips if ":" in ip
    ]

    path = parsed.path or "/"
    path_and_query = f"{path}?{parsed.query}" if parsed.query else path
    normalized_netloc = f"[{hostname}]" if ":" in hostname else hostname
    normalized_url = urlunsplit((scheme, normalized_netloc, path, parsed.query, ""))

    return ValidatedTarget(
        normalized_url=normalized_url,
        scheme=scheme,
        hostname=hostname,
        port=port,
        pinned_ip=ipv4_first[0],
        path_and_query=path_and_query,
    )


class _ReadableHTMLParser(HTMLParser):
    """Lightweight stdlib HTML-to-readable-text extractor."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self._title_parts: list[str] = []
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t == "title":
            self._in_title = True
        elif t in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth > 0:
            return
        if t == "title":
            self._in_title = False
        elif t in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self._title_parts.append(data)
        else:
            self._parts.append(data)

    @property
    def title(self) -> str:
        return re.sub(r"\s+", " ", "".join(self._title_parts)).strip()[:200]

    @property
    def text(self) -> str:
        raw = "".join(self._parts)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        non_empty = [ln for ln in lines if ln]
        return "\n\n".join(non_empty)


def extract_readable_page(raw_bytes: bytes, *, content_type: str, fallback_title: str) -> tuple[str, str]:
    """Decode HTML or plain text and return `(title, readable_text)`."""
    decoded = raw_bytes.decode("utf-8", errors="replace")
    ct_lower = (content_type or "").lower()
    if "text/plain" in ct_lower:
        cleaned = re.sub(r"\r\n?", "\n", decoded).strip()
        return fallback_title, cleaned

    parser = _ReadableHTMLParser()
    parser.feed(decoded)
    parser.close()
    title = parser.title or fallback_title
    return title, parser.text


def _build_pinned_url(target: ValidatedTarget) -> str:
    ip_host = f"[{target.pinned_ip}]" if ":" in target.pinned_ip else target.pinned_ip
    return f"{target.scheme}://{ip_host}:{target.port}{target.path_and_query}"


def fetch_and_extract_url(
    raw_url: str,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    total_timeout_seconds: float = DEFAULT_TOTAL_TIMEOUT_SECONDS,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    resolver: Callable[..., list[tuple]] = socket.getaddrinfo,
    transport: httpx.BaseTransport | None = None,
) -> ImportedWebPage:
    """Safely fetch a public web page with DNS pinning, redirect checks, and streaming caps."""
    deadline = time.monotonic() + total_timeout_seconds
    current_url = raw_url.strip()

    with httpx.Client(
        follow_redirects=False,
        transport=transport,
        headers={
            "User-Agent": "NexusIQ-Importer/2.2 (+https://nexusiq.ai)",
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
            "Accept-Encoding": "gzip, deflate",
        },
    ) as client:
        for _hop in range(max_redirects + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise URLImportError("Timed out while fetching web page.")

            target = validate_url_and_resolve(current_url, resolver=resolver)
            pinned_url = _build_pinned_url(target)

            req_timeout = httpx.Timeout(
                connect=min(5.0, remaining),
                read=remaining,
                write=min(5.0, remaining),
                pool=min(5.0, remaining),
            )
            request = client.build_request(
                "GET",
                pinned_url,
                headers={"Host": target.hostname},
                timeout=req_timeout,
                extensions={"sni_hostname": target.hostname},
            )

            try:
                response = client.send(request, stream=True)
            except httpx.TimeoutException as exc:
                raise URLImportError("Timed out while fetching web page.") from exc
            except httpx.HTTPError as exc:
                raise URLImportError(f"Could not fetch URL: {exc}") from exc

            try:
                if response.status_code in _REDIRECT_STATUSES:
                    location = (response.headers.get("location") or "").strip()
                    if not location:
                        raise URLImportError("Received redirect response without a Location header.")
                    current_url = urljoin(target.normalized_url, location)
                    continue

                if response.status_code >= 400:
                    raise URLImportError(f"Remote page returned HTTP {response.status_code}.")

                content_type = (response.headers.get("content-type") or "text/html").split(";")[0].strip().lower()
                if not any(content_type.startswith(allowed) for allowed in _ALLOWED_CONTENT_TYPES):
                    raise URLImportError(
                        f"Unsupported content type '{content_type}'. Only HTML and plain text web pages can be imported."
                    )

                buf = bytearray()
                for chunk in response.iter_bytes(chunk_size=16384):
                    if time.monotonic() > deadline:
                        raise URLImportError("Timed out while reading web page content.")
                    buf.extend(chunk)
                    if len(buf) > max_bytes:
                        raise URLImportError(
                            f"Web page exceeds the {max_bytes // (1024 * 1024)} MB decompressed size limit."
                        )

                fallback_title = target.hostname
                title, readable_text = extract_readable_page(
                    bytes(buf),
                    content_type=content_type,
                    fallback_title=fallback_title,
                )
                if len(readable_text.strip()) < MIN_READABLE_CHARS:
                    raise URLImportError(
                        "No readable text found on this page. It may require JavaScript to render (SPA pages are not yet supported)."
                    )

                markdown_doc = f"# {title}\n\nSource: {target.normalized_url}\n\n{readable_text}\n"
                return ImportedWebPage(
                    source_url=target.normalized_url,
                    title=title,
                    markdown_content=markdown_doc,
                    text_length=len(readable_text),
                )
            finally:
                response.close()

    raise URLImportError(f"Too many redirects (exceeded {max_redirects} hops).")
