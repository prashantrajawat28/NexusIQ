/**
 * NexusIQ Embeddable Shadow DOM Widget (v2.2)
 *
 * - Isolated Shadow Root (`:host { all: initial }`) — zero CSS leaks in or out
 * - Animated conic-gradient AI Orb + SVG launcher icons + custom avatar URL
 * - Automatic WCAG contrast text (`--on`), Light/Dark/Auto theme, Left/Right corner
 * - Remote config via `GET /external/config` (with `localStorage` stale-while-revalidate)
 * - SSE streaming via `POST /external/chat/stream` (`X-API-Key`, public-docs only)
 * - Live preview API: `el.setConfig({ branding, behavior })` for Widget Studio
 */
(() => {
  if (typeof window === 'undefined' || !window.customElements) return;
  if (customElements.get('nexusiq-widget')) return;

  const ICONS = {
    chat: '<path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5Z"/>',
    sparkle: '<path d="M12 3l2 7 7 2-7 2-2 7-2-7-7-2 7-2Z"/>',
    help: '<path d="M9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2M12 18h.01"/><circle cx="12" cy="12" r="10"/>',
  };
  const ORB = '<span class="orb" aria-hidden="true"></span>';
  const svg = (p) =>
    `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;

  const esc = (s) =>
    String(s).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[c]));

  // Escape first, then format: model output can never inject HTML or external phishing links.
  function markdown(src) {
    const inline = (s) =>
      s
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, url) => {
          try {
            const u = new URL(url);
            if (u.origin === window.location.origin) {
              return `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`;
            }
          } catch {}
          return `${label} (${url})`;
        });
    return esc(src)
      .split(/```/)
      .map((part, i) => {
        if (i % 2) return `<pre><code>${part.replace(/^\w*\n/, '')}</code></pre>`;
        return part
          .split(/\n{2,}/)
          .filter((b) => b.trim())
          .map((block) => {
            const lines = block.trim().split('\n');
            for (const [tag, re] of [
              ['ul', /^\s*[-*•]\s+/],
              ['ol', /^\s*\d+\.\s+/],
            ]) {
              if (lines.every((l) => re.test(l))) {
                return `<${tag}>${lines
                  .map((l) => `<li>${inline(l.replace(re, ''))}</li>`)
                  .join('')}</${tag}>`;
              }
            }
            return `<p>${lines
              .map((l) => inline(l.replace(/^#+\s*/, '')))
              .join('<br>')}</p>`;
          })
          .join('');
      })
      .join('');
  }

  const CSS = `
  :host{all:initial;--bg:#fff;--soft:#f3f4f6;--fg:#111827;--muted:#5b6472;--line:#e5e7eb;font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif}
  :host([data-theme=dark]){--bg:#111318;--soft:#1d2028;--fg:#f3f4f6;--muted:#a3a9b6;--line:#2b2f39}
  *{box-sizing:border-box;margin:0;padding:0;font-family:inherit}
  .launch,.panel{position:fixed;right:20px;z-index:2147483000}
  :host([data-pos=left]) .launch,:host([data-pos=left]) .panel{right:auto;left:20px}
  :host([preview]) .launch,:host([preview]) .panel,:host([inline-preview="true"]) .launch,:host([inline-preview="true"]) .panel{position:absolute}
  button{cursor:pointer;border:0;background:none;color:inherit}
  button:focus-visible,a:focus-visible{outline:2px solid var(--p);outline-offset:2px}
  .launch{bottom:20px;width:58px;height:58px;border-radius:50%;background:var(--p);color:var(--on);display:grid;place-items:center;box-shadow:0 10px 30px #0004;transition:transform .2s}
  .launch:hover{transform:scale(1.06)}
  .panel{bottom:90px;width:384px;max-width:calc(100% - 24px);height:min(580px,calc(100dvh - 110px));display:flex;flex-direction:column;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:20px;overflow:hidden;box-shadow:0 24px 60px #0004;opacity:0;visibility:hidden;transform:translateY(12px) scale(.97);transform-origin:bottom right;transition:.22s ease}
  :host([preview]) .panel,:host([inline-preview="true"]) .panel{height:min(480px,calc(100% - 104px))}
  :host([data-pos=left]) .panel{transform-origin:bottom left}
  .panel.open{opacity:1;visibility:visible;transform:none}
  header{display:flex;align-items:center;gap:12px;padding:14px 14px 14px 16px;border-bottom:1px solid var(--line)}
  .av{width:40px;height:40px;border-radius:12px;background:var(--p);color:var(--on);display:grid;place-items:center;overflow:hidden;flex-shrink:0}
  .av img{width:100%;height:100%;object-fit:cover}
  .name{font-size:15px;font-weight:650}.status{font-size:12px;color:var(--muted)}
  .status::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:#10b981;margin-right:6px}
  .close{margin-left:auto;width:40px;height:40px;border-radius:10px;font-size:22px}.close:hover{background:var(--soft)}
  .log{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;font-size:14px;line-height:1.55;overscroll-behavior:contain}
  .msg{max-width:86%;padding:10px 14px;border-radius:16px;overflow-wrap:anywhere}
  .bot{align-self:flex-start;background:var(--soft);border-bottom-left-radius:4px}
  .user{align-self:flex-end;background:var(--p);color:var(--on);border-bottom-right-radius:4px;white-space:pre-wrap}
  .msg p+p,.msg ul,.msg ol,.msg pre{margin-top:8px}.msg ul,.msg ol{padding-left:18px}
  .msg code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;background:rgba(127,127,127,.14);padding:1px 5px;border-radius:5px}
  .msg pre{overflow-x:auto;background:#0b0d12;color:#f3f4f6;padding:10px;border-radius:8px;font-size:12px}
  .msg pre code{background:none;padding:0}
  .msg a{color:inherit;text-decoration:underline}
  .chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto;padding-top:4px}
  .chips button{border:1px solid var(--line);border-radius:18px;padding:7px 13px;font-size:13px;text-align:left;background:var(--bg);color:var(--fg);transition:background .15s}.chips button:hover{background:var(--soft)}
  .typing i{display:inline-block;width:6px;height:6px;margin:0 2px;border-radius:50%;background:var(--muted);animation:b 1s infinite}
  .typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}
  @keyframes b{40%{transform:translateY(-4px)}}
  form{display:flex;align-items:flex-end;gap:8px;margin:12px;padding:5px 5px 5px 14px;border:1px solid var(--line);border-radius:16px;transition:border-color .15s,box-shadow .15s}
  form:focus-within{border-color:var(--p);box-shadow:0 0 0 3px color-mix(in srgb,var(--p) 16%,transparent)}
  textarea{flex:1;resize:none;border:0;background:none;color:var(--fg);font-size:14px;line-height:20px;padding:9px 0;max-height:100px;outline:none}
  textarea:focus,textarea:focus-visible{outline:none}
  .send{width:38px;height:38px;border-radius:11px;background:var(--p);color:var(--on);font-size:18px;flex-shrink:0}.send:disabled{opacity:.4}
  .orb{display:block;position:relative;width:100%;height:100%;border-radius:50%;overflow:hidden;background:#0b1026;isolation:isolate}
  .orb::before{content:"";position:absolute;inset:-20%;background:conic-gradient(var(--p),#22d3ee,#a855f7,#ec4899,var(--p));filter:blur(6px);animation:spin 6s linear infinite}
  .orb::after{content:"";position:absolute;inset:0;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fffd,#fff0 38%);box-shadow:inset 0 0 12px #fff8}
  .thinking .orb::before{animation-duration:1.2s}
  .launch.has-orb{background:#0b1026;box-shadow:0 0 0 1px #fff3,0 8px 32px #6366f199}
  .av:has(.orb){border-radius:50%}
  @keyframes spin{to{transform:rotate(360deg)}}
  @media(max-width:480px){
    :host(:not([preview]):not([inline-preview="true"])) .panel{inset:0;width:100%;max-width:100%;height:100dvh;border:0;border-radius:0}
    textarea{font-size:16px}
  }
  @media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}`;

  class NexusIQWidget extends HTMLElement {
    connectedCallback() {
      if (this.shadowRoot) return;
      this.attachShadow({ mode: 'open' });
      this.preview = this.hasAttribute('preview') || this.getAttribute('inline-preview') === 'true';
      this.demoMode = this.getAttribute('demo-mode') === 'true';
      this.key = this.getAttribute('data-key') || '';
      this.api = (this.getAttribute('api-base') || '').replace(/\/$/, '');
      this.sessionId = 'ext_' + Math.random().toString(36).slice(2, 10);
      this.cacheKey = 'nexusiq:' + this.key.slice(-8);

      if (this.preview) return this.setConfig(this.pending || {});

      let cached;
      try {
        cached = JSON.parse(localStorage.getItem(this.cacheKey));
      } catch {}
      this.render(cached || {});
      this.load(cached);
    }

    async load(cached) {
      if (!this.api || !this.key) return;
      let remote = cached || {};
      try {
        const opts = { headers: { 'X-API-Key': this.key } };
        if (typeof AbortSignal !== 'undefined' && AbortSignal.timeout) {
          opts.signal = AbortSignal.timeout(cached ? 60000 : 4000);
        }
        const r = await fetch(this.api + '/external/config', opts);
        if (r.ok) {
          const { branding = {}, behavior = {} } = await r.json();
          remote = { branding, behavior };
          try {
            localStorage.setItem(this.cacheKey, JSON.stringify(remote));
          } catch {}
        }
      } catch {}

      // Don't redraw under someone who is already chatting.
      if (!this.used && (!cached || JSON.stringify(cached) !== JSON.stringify(remote))) {
        this.render(remote);
      }

      const seen = this.cacheKey + ':opened';
      try {
        if (remote.behavior?.auto_open && window.innerWidth > 480 && !sessionStorage.getItem(seen)) {
          sessionStorage.setItem(seen, '1');
          setTimeout(() => this.toggle(true, false), 1500);
        }
      } catch {}
    }

    // Public: Widget Studio calls this for live preview.
    setConfig(cfg) {
      this.pending = cfg;
      if (this.shadowRoot) this.render(cfg);
    }

    // Precedence: remote config > HTML attribute > default
    settings({ branding: b = {}, behavior: h = {} }) {
      const attr = (n) => this.getAttribute(n);
      const color =
        [b.primary_color, attr('primary-color')].find((c) => /^#[0-9a-f]{6}$/i.test(c || '')) ||
        '#2563EB';
      return {
        color,
        theme: b.theme || 'light',
        position: b.position || 'right',
        icon: ICONS[b.launcher_icon] ? svg(ICONS[b.launcher_icon]) : ORB,
        avatar: /^https:\/\//.test(b.avatar_url || '') ? b.avatar_url : '',
        name: b.bot_name || attr('bot-name') || 'NexusIQ Assistant',
        welcome: h.welcome_message || attr('welcome-message') || 'Hi! How can I help you today?',
        starters: (Array.isArray(h.starter_questions) ? h.starter_questions : [])
          .map((q) => String(q || '').trim())
          .filter(Boolean)
          .slice(0, 4),
      };
    }

    render(cfg) {
      const s = (this.s = this.settings(cfg));
      const wasOpen = this.preview || Boolean(this.shadowRoot.querySelector('.panel.open'));
      const [r, g, b] = [1, 3, 5]
        .map((i) => parseInt(s.color.slice(i, i + 2), 16) / 255)
        .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
      this.style.setProperty('--p', s.color);
      this.style.setProperty('--on', 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? '#000' : '#fff');

      const dark =
        s.theme === 'dark' ||
        (s.theme === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
      this.dataset.theme = dark ? 'dark' : 'light';
      this.dataset.pos = s.position;

      this.shadowRoot.innerHTML = `<style>${CSS}</style>
        <section class="panel" role="dialog" aria-label="${esc(s.name)}">
          <header>
            <div class="av">${s.avatar ? `<img src="${esc(s.avatar)}" alt="">` : ORB}</div>
            <div>
              <div class="name">${esc(s.name)}</div>
              <div class="status">Online · Powered by NexusIQ</div>
            </div>
            <button type="button" class="close" aria-label="Close chat">×</button>
          </header>
          <div class="log" aria-live="polite">
            <div class="msg bot">${markdown(s.welcome)}</div>
            <div class="chips"></div>
          </div>
          <form>
            <textarea rows="1" maxlength="2000" placeholder="Ask a question..." aria-label="Your question"></textarea>
            <button type="submit" class="send" aria-label="Send">↑</button>
          </form>
        </section>
        <button type="button" class="launch ${s.icon === ORB ? 'has-orb' : ''}" aria-label="Open chat" aria-expanded="false">${s.icon}</button>`;

      const $ = (q) => this.shadowRoot.querySelector(q);
      this.$ = $;

      s.starters.forEach((q) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = q;
        btn.onclick = () => this.send(q);
        $('.chips').append(btn);
      });

      $('.launch').onclick = () => this.toggle(!$('.panel').classList.contains('open'));
      $('.close').onclick = () => this.toggle(false);
      $('.panel').onkeydown = (e) => {
        if (e.key === 'Escape') this.toggle(false);
      };

      const input = $('textarea');
      input.oninput = () => {
        input.style.height = 'auto';
        input.style.height = input.scrollHeight + 'px';
      };
      input.onkeydown = (e) => {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          $('form').requestSubmit();
        }
      };
      $('form').onsubmit = (e) => {
        e.preventDefault();
        this.send(input.value);
      };

      if (wasOpen) this.toggle(true, false);
    }

    toggle(open, focus = true) {
      this.$('.panel').classList.toggle('open', open);
      this.$('.launch').setAttribute('aria-expanded', String(open));
      if (focus) setTimeout(() => this.$(open ? 'textarea' : '.launch')?.focus(), 50);
    }

    add(cls, html) {
      const el = document.createElement('div');
      el.className = 'msg ' + cls;
      el.innerHTML = html;
      this.$('.log').append(el);
      this.$('.log').scrollTop = this.$('.log').scrollHeight;
      return el;
    }

    async send(text) {
      text = text.trim();
      if (!text || this.busy) return;
      this.busy = this.used = true;
      this.$('.panel').classList.add('thinking');
      this.$('.send').disabled = true;
      this.$('.chips')?.remove();
      this.$('textarea').value = '';
      this.$('textarea').style.height = 'auto';
      this.add('user', esc(text));
      const bubble = this.add(
        'bot',
        '<span class="typing" aria-label="Typing"><i></i><i></i><i></i></span>'
      );
      const log = this.$('.log');
      let answer = '';

      try {
        if (this.preview || this.demoMode) {
          const reply =
            '**Live Preview Reply:** Your widget is styled and ready! Once you click **Save to Live Websites**, visitors on your site will receive verified answers streamed from your public documents.';
          for (const word of reply.split(' ')) {
            answer += (answer ? ' ' : '') + word;
            bubble.innerHTML = markdown(answer);
            log.scrollTop = log.scrollHeight;
            await new Promise((r) => setTimeout(r, 22));
          }
        } else {
          const res = await fetch(this.api + '/external/chat/stream', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Accept: 'text/event-stream',
              'X-API-Key': this.key,
            },
            body: JSON.stringify({ message: text, session_id: this.sessionId }),
          });
          if (!res.ok) throw new Error(String(res.status));
          const reader = res.body.getReader();
          const decoder = new TextDecoder('utf-8');
          let buf = '';
          for (;;) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            const events = buf.split(/\r?\n\r?\n/);
            buf = events.pop() || '';
            for (const ev of events) {
              const data = ev
                .split(/\r?\n/)
                .filter((l) => l.startsWith('data:'))
                .map((l) => l.slice(5).replace(/^ /, ''))
                .join('\n');
              const token = this.token(data);
              if (!token) continue;
              const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
              answer += token;
              bubble.innerHTML = markdown(answer);
              if (atBottom) log.scrollTop = log.scrollHeight;
            }
          }
          if (!answer) throw new Error('empty');
        }
      } catch {
        bubble.innerHTML = markdown(
          (answer ? answer + '\n\n' : '') +
            'The reply was interrupted. Please send your question again.'
        );
      }

      this.busy = false;
      this.$('.panel').classList.remove('thinking');
      this.$('.send').disabled = false;
    }

    token(data) {
      if (!data || data === '[DONE]') return '';
      try {
        const j = JSON.parse(data);
        if (typeof j !== 'object' || j === null) return String(j);
        return j.text ?? j.token ?? j.delta ?? (j.type === 'token' ? j.content : '') ?? '';
      } catch {
        return data;
      }
    }
  }

  customElements.define('nexusiq-widget', NexusIQWidget);
})();
