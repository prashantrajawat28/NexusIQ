/**
 * NexusIQ Embeddable Shadow DOM Widget (v2.1)
 *
 * Mounts `<nexusiq-widget>` inside an open Shadow Root so host website styles
 * never distort the widget and widget styles never leak onto the host DOM.
 * - Enforces >= 44px x 44px interactive tap targets
 * - Supports `prefers-reduced-motion`
 * - Connects to `POST /external/chat/stream` with `X-API-Key` (or local demo preview)
 */

(function () {
  if (typeof window === 'undefined' || !window.customElements) return;
  if (window.customElements.get('nexusiq-widget')) return;

  class NexusIQWidget extends HTMLElement {
    static get observedAttributes() {
      return [
        'data-key',
        'api-base',
        'bot-name',
        'welcome-message',
        'primary-color',
        'avatar-url',
        'default-open',
        'demo-mode',
        'inline-preview',
      ];
    }

    constructor() {
      super();
      this.attachShadow({ mode: 'open' });
      this._open = null;
      this._messages = [];
      this._streaming = false;
      this._sessionId = 'ext_' + Math.random().toString(36).slice(2, 10);
    }

    connectedCallback() {
      if (this._open === null) {
        const inlinePreview = this.getAttribute('inline-preview') === 'true';
        const defaultOpen = this.getAttribute('default-open') === 'true';
        this._open = inlinePreview || defaultOpen;
      }
      this._ensureWelcome();
      this.render();
    }

    attributeChangedCallback() {
      this._ensureWelcome();
      this.render();
    }

    _ensureWelcome() {
      const welcome =
        this.getAttribute('welcome-message') ||
        'Ask about enterprise SLAs, pricing tiers, or live order status.';
      if (this._messages.length === 0) {
        this._messages.push({ role: 'assistant', text: welcome });
      } else if (this._messages[0] && this._messages[0].role === 'assistant') {
        this._messages[0].text = welcome;
      }
    }

    async _sendMessage(text) {
      const trimmed = (text || '').trim();
      if (!trimmed || this._streaming) return;

      this._messages.push({ role: 'user', text: trimmed });
      const assistantIdx = this._messages.length;
      this._messages.push({ role: 'assistant', text: '' });
      this._streaming = true;
      this.render();

      const isDemo = this.getAttribute('demo-mode') === 'true';
      const apiBase = this.getAttribute('api-base') || '/api';
      const apiKey = this.getAttribute('data-key') || '';

      try {
        if (isDemo) {
          const reply =
            'Verified via NexusIQ Shadow DOM Widget (allow_memory_write=false): Enterprise SLA guarantees 99.99% uptime with 15-minute P1 response. Source: Q3_2026_Vendor_SLA_Master.pdf (p.3).';
          for (const chunk of reply.split(' ')) {
            this._messages[assistantIdx].text +=
              (this._messages[assistantIdx].text ? ' ' : '') + chunk;
            this.render();
            await new Promise((r) => setTimeout(r, 24));
          }
        } else {
          const res = await fetch(`${apiBase}/external/chat/stream`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Accept: 'text/event-stream',
              'X-API-Key': apiKey,
            },
            body: JSON.stringify({
              message: trimmed,
              session_id: this._sessionId,
            }),
          });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const reader = res.body.getReader();
          const decoder = new TextDecoder('utf-8');
          let buffer = '';
          while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const frames = buffer.split('\n\n');
            buffer = frames.pop() || '';
            for (const frame of frames) {
              const dataLine = frame
                .split('\n')
                .find((l) => l.startsWith('data:'));
              if (!dataLine) continue;
              try {
                const payload = JSON.parse(dataLine.slice(5).trim());
                if (payload.text) {
                  this._messages[assistantIdx].text += payload.text;
                  this.render();
                }
              } catch {
                // ignore malformed frame
              }
            }
          }
        }
      } catch (err) {
        this._messages[assistantIdx].text =
          'Unable to reach NexusIQ external stream endpoint. Verify X-API-Key and allowed origin.';
      } finally {
        this._streaming = false;
        this.render();
      }
    }

    _formatMessage(raw) {
      const escaped = String(raw || '...')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
      const inline = (s) =>
        s
          .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
          .replace(/`([^`]+)`/g, '<code>$1</code>');

      const lines = escaped.split(/\r?\n/);
      const out = [];
      let inList = false;
      for (const line of lines) {
        const bullet = line.match(/^\s*[-*•]\s+(.+)$/);
        if (bullet) {
          if (!inList) {
            out.push('<ul>');
            inList = true;
          }
          out.push(`<li>${inline(bullet[1])}</li>`);
        } else {
          if (inList) {
            out.push('</ul>');
            inList = false;
          }
          if (line.trim()) {
            out.push(`<div>${inline(line)}</div>`);
          }
        }
      }
      if (inList) out.push('</ul>');
      return out.join('') || '...';
    }

    render() {
      const botName = this.getAttribute('bot-name') || 'NexusIQ Assistant';
      const primary = this.getAttribute('primary-color') || '#2563EB';
      const avatarUrl = (this.getAttribute('avatar-url') || '').trim();
      const inlinePreview = this.getAttribute('inline-preview') === 'true';

      const sparkIconSvg = `
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M12 2L14.6 9.4L22 12L14.6 14.6L12 22L9.4 14.6L2 12L9.4 9.4L12 2Z" fill="currentColor"/>
        </svg>
      `;
      const launcherIconSvg = `
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M20 2H4C2.9 2 2 2.9 2 4V22L6 18H20C21.1 18 22 17.1 22 16V4C22 2.9 21.1 2 20 2Z" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>
          <path d="M12 6.5L13.2 9.8L16.5 11L13.2 12.2L12 15.5L10.8 12.2L7.5 11L10.8 9.8L12 6.5Z" fill="currentColor"/>
        </svg>
      `;
      const safeAvatarUrl = /^https?:\/\//i.test(avatarUrl) ? avatarUrl.replace(/"/g, '&quot;') : '';
      const avatarMarkup = safeAvatarUrl
        ? `<img src="${safeAvatarUrl}" alt="${botName}" />`
        : sparkIconSvg;

      this.shadowRoot.innerHTML = `
        <style>
          :host {
            --nx-primary: ${primary};
            --nx-bg: #FFFFFF;
            --nx-canvas: #F8FAFC;
            --nx-border: #E2E8F0;
            --nx-ink: #0F172A;
            --nx-muted: #64748B;
            font-family: Inter, system-ui, -apple-system, sans-serif;
            display: block;
            ${
              inlinePreview
                ? 'position: relative; width: 100%; max-width: 360px;'
                : 'position: fixed; bottom: 20px; right: 20px; z-index: 2147483000;'
            }
          }
          * { box-sizing: border-box; }
          .panel {
            width: 360px;
            max-width: 100%;
            border-radius: 8px;
            border: 1px solid #CBD5E1;
            background: var(--nx-bg);
            box-shadow: 0 8px 24px -4px rgba(15, 23, 42, 0.12);
            overflow: hidden;
            display: flex;
            flex-direction: column;
          }
          .header {
            background: #0F172A;
            color: #F8FAFC;
            padding: 12px 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            border-bottom: 1px solid #1E293B;
          }
          .brand {
            display: flex;
            align-items: center;
            gap: 10px;
          }
          .avatar {
            position: relative;
            width: 32px;
            height: 32px;
            border-radius: 8px;
            background: var(--nx-primary);
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            color: #FFFFFF;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.2);
          }
          .avatar img {
            width: 100%;
            height: 100%;
            object-fit: cover;
            border-radius: 8px;
          }
          .online-dot {
            position: absolute;
            right: -2px;
            bottom: -2px;
            width: 9px;
            height: 9px;
            border-radius: 9999px;
            background: #10B981;
            border: 2px solid #0F172A;
          }
          .title {
            font-size: 14px;
            font-weight: 600;
          }
          .badge {
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 11px;
            color: #34D399;
          }
          .typing {
            display: inline-flex;
            align-items: center;
            gap: 4px;
            padding: 3px 2px;
          }
          .typing span {
            width: 6px;
            height: 6px;
            border-radius: 9999px;
            background: #94A3B8;
            animation: nxBounce 1.2s infinite ease-in-out;
          }
          .typing span:nth-child(2) { animation-delay: 0.16s; }
          .typing span:nth-child(3) { animation-delay: 0.32s; }
          @keyframes nxBounce {
            0%, 80%, 100% { transform: scale(0.7); opacity: 0.45; }
            40% { transform: scale(1); opacity: 1; }
          }
          .toggle-btn {
            min-width: 44px;
            min-height: 44px;
            border-radius: 6px;
            border: 1px solid #334155;
            background: #1E293B;
            color: #F8FAFC;
            font-size: 13px;
            cursor: pointer;
          }
          .messages {
            background: var(--nx-canvas);
            padding: 12px;
            height: 260px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 8px;
          }
          .msg {
            font-size: 13px;
            line-height: 19px;
            padding: 9px 11px;
            border-radius: 6px;
            max-width: 90%;
            word-wrap: break-word;
          }
          .msg strong {
            font-weight: 600;
          }
          .msg code {
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 12px;
            background: #F1F5F9;
            padding: 1px 4px;
            border-radius: 4px;
          }
          .msg ul {
            margin: 6px 0 0 0;
            padding-left: 16px;
          }
          .msg li {
            margin-bottom: 3px;
          }
          .msg.assistant {
            background: #FFFFFF;
            color: var(--nx-ink);
            border: 1px solid var(--nx-border);
            align-self: flex-start;
          }
          .msg.user {
            background: var(--nx-primary);
            color: #FFFFFF;
            align-self: flex-end;
          }
          .composer {
            display: flex;
            gap: 6px;
            padding: 10px;
            border-top: 1px solid var(--nx-border);
            background: #FFFFFF;
          }
          .composer input {
            flex: 1;
            min-height: 44px;
            padding: 0 12px;
            border-radius: 6px;
            border: 1px solid #CBD5E1;
            font-size: 13px;
            color: var(--nx-ink);
          }
          .composer button {
            min-width: 44px;
            min-height: 44px;
            padding: 0 14px;
            border-radius: 6px;
            border: none;
            background: var(--nx-primary);
            color: #FFFFFF;
            font-size: 13px;
            font-weight: 500;
            cursor: pointer;
          }
          .launcher {
            position: relative;
            width: 56px;
            height: 56px;
            border-radius: 9999px;
            border: 2px solid rgba(255, 255, 255, 0.2);
            background: var(--nx-primary);
            color: #FFFFFF;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow: 0 10px 28px -4px rgba(15, 23, 42, 0.28);
            transition: transform 150ms ease, box-shadow 150ms ease;
          }
          .launcher:hover {
            transform: translateY(-2px) scale(1.04);
            box-shadow: 0 14px 32px -4px rgba(15, 23, 42, 0.34);
          }
          .launcher-dot {
            position: absolute;
            top: 2px;
            right: 2px;
            width: 12px;
            height: 12px;
            border-radius: 9999px;
            background: #10B981;
            border: 2px solid #FFFFFF;
          }
          @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
              animation-duration: 0.01ms !important;
              transition-duration: 0.01ms !important;
            }
          }
        </style>
        ${
          this._open
            ? `
          <div class="panel" role="region" aria-label="${botName}">
            <div class="header">
              <div class="brand">
                <div class="avatar">
                  ${avatarMarkup}
                  <span class="online-dot" aria-hidden="true"></span>
                </div>
                <div>
                  <div class="title">${botName}</div>
                  <div class="badge">Powered by NexusIQ · Verified Answers</div>
                </div>
              </div>
              <button type="button" class="toggle-btn" id="nx-close" aria-label="Minimize widget">—</button>
            </div>
            <div class="messages" id="nx-messages">
              ${this._messages
                .map((m) => {
                  if (m.role === 'assistant' && !m.text && this._streaming) {
                    return `<div class="msg assistant" aria-label="Thinking"><span class="typing"><span></span><span></span><span></span></span></div>`;
                  }
                  return `<div class="msg ${m.role}">${this._formatMessage(m.text)}</div>`;
                })
                .join('')}
            </div>
            <form class="composer" id="nx-form">
              <input id="nx-input" type="text" placeholder="Ask a question..." aria-label="Message input" />
              <button type="submit" id="nx-send">Send</button>
            </form>
          </div>`
            : `<button type="button" class="launcher" id="nx-open" aria-label="Open ${botName}" title="${botName}">${launcherIconSvg}<span class="launcher-dot" aria-hidden="true"></span></button>`
        }
      `;

      const closeBtn = this.shadowRoot.getElementById('nx-close');
      if (closeBtn) {
        closeBtn.addEventListener('click', () => {
          this._open = false;
          this.render();
        });
      }

      const openBtn = this.shadowRoot.getElementById('nx-open');
      if (openBtn) {
        openBtn.addEventListener('click', () => {
          this._open = true;
          this.render();
        });
      }

      const form = this.shadowRoot.getElementById('nx-form');
      if (form) {
        form.addEventListener('submit', (e) => {
          e.preventDefault();
          const inputEl = this.shadowRoot.getElementById('nx-input');
          if (inputEl && inputEl.value.trim()) {
            const val = inputEl.value;
            inputEl.value = '';
            this._sendMessage(val);
          }
        });
      }

      const msgsEl = this.shadowRoot.getElementById('nx-messages');
      if (msgsEl) {
        msgsEl.scrollTop = msgsEl.scrollHeight;
      }
    }
  }

  window.customElements.define('nexusiq-widget', NexusIQWidget);
})();
