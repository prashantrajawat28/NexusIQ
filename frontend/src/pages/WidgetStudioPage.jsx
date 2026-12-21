import React, { useEffect, useRef, useState } from 'react';
import {
  Copy,
  Check,
  ShieldCheck,
  Code2,
  MessageSquare,
  Globe,
  CheckCircle2,
} from 'lucide-react';

const BRAND_SWATCHES = [
  { name: 'Royal Blue', hex: '#2563EB' },
  { name: 'Emerald', hex: '#10B981' },
  { name: 'Cyan', hex: '#0EA5E9' },
  { name: 'Amber', hex: '#D97706' },
];

export default function WidgetStudioPage({ user }) {
  const [activeSubTab, setActiveSubTab] = useState('widget');
  const [botName, setBotName] = useState('Acme Support AI');
  const [welcomeMsg, setWelcomeMsg] = useState(
    'Ask about enterprise SLAs, pricing tiers, or live order status.'
  );
  const [primaryColor, setPrimaryColor] = useState('#2563EB');
  const [scopes, setScopes] = useState({
    documents: true,
    api: true,
    public_sql: false,
  });
  const [copied, setCopied] = useState(false);
  const widgetHostRef = useRef(null);

  // Load standalone Shadow DOM Web Component script once for live sandbox preview
  useEffect(() => {
    if (!customElements.get('nexusiq-widget')) {
      const script = document.createElement('script');
      script.src = '/widget.v2.js';
      script.async = true;
      document.head.appendChild(script);
    }
  }, []);

  // Push live customizer attributes directly onto the <nexusiq-widget> element
  useEffect(() => {
    const host = widgetHostRef.current;
    if (!host) return;
    let el = host.querySelector('nexusiq-widget');
    if (!el) {
      el = document.createElement('nexusiq-widget');
      host.appendChild(el);
    }
    el.setAttribute('data-key', 'mtl_live_8f4a9921c0');
    el.setAttribute('bot-name', botName);
    el.setAttribute('welcome-message', welcomeMsg);
    el.setAttribute('primary-color', primaryColor);
    el.setAttribute('demo-mode', 'true');
    el.setAttribute('inline-preview', 'true');
  }, [botName, welcomeMsg, primaryColor]);

  const activeScopeList = Object.entries(scopes)
    .filter(([, enabled]) => enabled)
    .map(([k]) => k)
    .join(',');

  const embedSnippet = `<script src="https://cdn.nexusiq.ai/widget.v2.js" data-key="mtl_live_8f4a9921c0" data-tenant="${
    user?.company_id || 'acme_corp'
  }" data-scopes="${activeScopeList}" async></script>`;

  const handleCopy = () => {
    navigator.clipboard?.writeText(embedSnippet);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Header */}
      <header className="flex min-h-[56px] shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#FFFFFF] px-6 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="font-display text-[17px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Widget Studio &amp; Workplace Channels
          </h1>
          <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#10B981]/30 bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#059669]">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>VMG: allow_memory_write=false</span>
          </span>
        </div>

        <div className="flex shrink-0 items-center gap-1 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] p-1">
          <button
            type="button"
            onClick={() => setActiveSubTab('widget')}
            className={`whitespace-nowrap rounded-sm px-3 py-1 text-[13px] font-medium ${
              activeSubTab === 'widget'
                ? 'bg-[#FFFFFF] text-[#0F172A] shadow-sm'
                : 'text-[#475569] hover:text-[#0F172A]'
            }`}
          >
            Shadow DOM Widget
          </button>
          <button
            type="button"
            onClick={() => setActiveSubTab('channels')}
            className={`whitespace-nowrap rounded-sm px-3 py-1 text-[13px] font-medium ${
              activeSubTab === 'channels'
                ? 'bg-[#FFFFFF] text-[#0F172A] shadow-sm'
                : 'text-[#475569] hover:text-[#0F172A]'
            }`}
          >
            Workplace Channels
          </button>
        </div>
      </header>

      {/* Split-Pane Body */}
      <div className="grid min-h-0 flex-1 grid-cols-1 overflow-hidden lg:grid-cols-12">
        {/* Left Pane: No-Code Controls & Embed Generator */}
        <div className="overflow-y-auto border-b border-[#E2E8F0] bg-[#FFFFFF] p-6 lg:col-span-5 lg:border-b-0 lg:border-r">
          {activeSubTab === 'widget' ? (
            <div className="space-y-6">
              <div>
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  White-Label Branding
                </h2>
                <p className="mt-1 text-[13px] text-[#64748B]">
                  Live changes update{' '}
                  <code className="rounded bg-[#F1F5F9] px-1 py-0.5 font-mono text-[12px] text-[#0F172A]">
                    companies.config
                  </code>{' '}
                  (
                  <code className="rounded bg-[#F1F5F9] px-1 py-0.5 font-mono text-[12px] text-[#0F172A]">
                    TenantWidgetConfig
                  </code>
                  ) with zero redeployment.
                </p>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                    Bot Display Name
                  </label>
                  <input
                    type="text"
                    value={botName}
                    onChange={(e) => setBotName(e.target.value)}
                    className="nx-input w-full"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                    Welcome Message
                  </label>
                  <textarea
                    rows={2}
                    value={welcomeMsg}
                    onChange={(e) => setWelcomeMsg(e.target.value)}
                    className="nx-input h-auto w-full py-2"
                  />
                </div>

                <div>
                  <label className="mb-2 block text-[13px] font-medium text-[#0F172A]">
                    Brand Primary Swatch
                  </label>
                  <div className="flex flex-wrap items-center gap-2.5">
                    {BRAND_SWATCHES.map((swatch) => {
                      const active = primaryColor === swatch.hex;
                      return (
                        <button
                          key={swatch.hex}
                          type="button"
                          onClick={() => setPrimaryColor(swatch.hex)}
                          className={`inline-flex items-center gap-2 rounded-sm border px-3 py-1.5 text-[13px] font-medium transition-colors ${
                            active
                              ? 'border-[#0F172A] bg-[#F1F5F9] text-[#0F172A]'
                              : 'border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]'
                          }`}
                        >
                          <span
                            className="h-3.5 w-3.5 rounded-full"
                            style={{ backgroundColor: swatch.hex }}
                          />
                          <span>{swatch.name}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Allowed Agent Scopes */}
                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                  <div className="mb-2 text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                    Allowed External Agent Scopes
                  </div>
                  <div className="space-y-2">
                    {[
                      { id: 'documents', label: 'Public Docs RAG (Company-Wide Only)' },
                      { id: 'api', label: 'Declared Read-Only REST APIs' },
                      { id: 'public_sql', label: 'Public Pricing SQL Allowlist' },
                    ].map((scope) => (
                      <label
                        key={scope.id}
                        className="flex cursor-pointer items-center gap-2.5 text-[13px] text-[#0F172A]"
                      >
                        <input
                          type="checkbox"
                          checked={scopes[scope.id]}
                          onChange={(e) =>
                            setScopes((prev) => ({ ...prev, [scope.id]: e.target.checked }))
                          }
                          className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB]"
                        />
                        <span>{scope.label}</span>
                      </label>
                    ))}
                  </div>
                </div>

                {/* VMG Memory Write-Block Notice */}
                <div className="flex items-start gap-2.5 rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3.5 text-[13px]">
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#059669]" />
                  <div>
                    <div className="font-semibold text-[#0F172A]">
                      Verifiable Memory Governance Enforced
                    </div>
                    <p className="mt-0.5 text-[12px] text-[#64748B]">
                      External widget sessions (`X-API-Key`) run with{' '}
                      <code className="font-mono text-[#0F172A]">allow_memory_write: false</code>,
                      preventing anonymous visitors from poisoning tenant episodic memory.
                    </p>
                  </div>
                </div>
              </div>

              {/* 1-Line Shadow DOM Embed Snippet (#0F172A) */}
              <div className="overflow-hidden rounded-md border border-[#1E293B] bg-[#0F172A]">
                <div className="flex items-center justify-between border-b border-[#1E293B] px-3.5 py-2">
                  <div className="flex items-center gap-2 font-mono text-[12px] text-[#94A3B8]">
                    <Code2 className="h-3.5 w-3.5 text-[#38BDF8]" />
                    <span>1-Line Shadow DOM Embed</span>
                  </div>
                  <button
                    type="button"
                    onClick={handleCopy}
                    className="inline-flex items-center gap-1.5 rounded-sm bg-[#1E293B] px-2.5 py-1 font-mono text-[12px] text-[#F8FAFC] hover:bg-[#334155]"
                  >
                    {copied ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-[#34D399]" />
                        <span>Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5 text-[#94A3B8]" />
                        <span>Copy Tag</span>
                      </>
                    )}
                  </button>
                </div>
                <pre className="overflow-x-auto p-3.5 font-mono text-[12px] leading-[19px] text-[#38BDF8]">
                  <code>{embedSnippet}</code>
                </pre>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div>
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  Workplace Chat Bridges (Mode D)
                </h2>
                <p className="mt-1 text-[13px] text-[#64748B]">
                  Connect Slack, Microsoft Teams, or a serverless Telegram Bot webhook directly to{' '}
                  <code className="font-mono text-[#0F172A]">POST /external/chat</code> using your
                  scoped tenant <code className="font-mono text-[#0F172A]">X-API-Key</code>.
                </p>
              </div>
              <div className="divide-y divide-[#E2E8F0] rounded-md border border-[#E2E8F0]">
                {[
                  {
                    name: 'Slack Workspace App',
                    status: 'Connected',
                    detail: 'OAuth Scopes: app_mentions:read, chat:write · Tenant RBAC Mapped',
                  },
                  {
                    name: 'Microsoft Teams Bot',
                    status: 'Ready to Bind',
                    detail: 'Azure Bot Framework Webhook → /channels/teams/events',
                  },
                  {
                    name: 'Serverless Telegram Bot Bridge',
                    status: 'Optional Zero-Cost',
                    detail: 'Forwards verified webhook updates to POST /external/chat + X-API-Key',
                  },
                ].map((ch) => (
                  <div key={ch.name} className="flex items-start justify-between gap-3 p-4">
                    <div>
                      <div className="flex items-center gap-2 font-medium text-[#0F172A]">
                        <MessageSquare className="h-4 w-4 text-[#2563EB]" />
                        <span>{ch.name}</span>
                      </div>
                      <p className="mt-1 text-[13px] text-[#64748B]">{ch.detail}</p>
                    </div>
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 font-mono text-[12px] text-[#059669]">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>{ch.status}</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Pane: Live Host Site Sandbox with <nexusiq-widget> */}
        <div className="flex flex-col overflow-hidden bg-[#F8FAFC] p-6 lg:col-span-7">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[#475569]">
              <Globe className="h-4 w-4 text-[#64748B]" />
              <span>Live Host Website Sandbox (`shop.acme-enterprise.io`)</span>
            </div>
            <span className="font-mono text-[12px] text-[#64748B]">
              Shadow Root Isolated · 44px Tap Targets
            </span>
          </div>

          <div className="relative flex flex-1 flex-col overflow-hidden rounded-md border border-[#CBD5E1] bg-[#FFFFFF] shadow-[0_8px_24px_-4px_rgba(15,23,42,0.08)]">
            {/* Mock Browser Chrome */}
            <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F1F5F9] px-4 py-2">
              <div className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" />
                <span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" />
                <span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" />
              </div>
              <div className="rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-0.5 font-mono text-[12px] text-[#475569]">
                https://shop.acme-enterprise.io/enterprise-sla
              </div>
              <div className="font-mono text-[12px] text-[#64748B]">TLS 1.3</div>
            </div>

            {/* Mock Host Storefront Body + Embedded Shadow DOM Widget */}
            <div className="relative flex-1 overflow-y-auto p-6">
              <div className="max-w-md space-y-3">
                <span className="font-mono text-[12px] uppercase tracking-wider text-[#64748B]">
                  Host Customer Page (External CSS)
                </span>
                <h3 className="font-display text-[22px] font-bold text-[#0F172A]">
                  Acme Enterprise Cloud Plans
                </h3>
                <p className="text-[14px] leading-[22px] text-[#475569]">
                  This simulated external storefront demonstrates Shadow DOM CSS isolation: global
                  host styles cannot bleed into the floating{' '}
                  <code className="font-mono text-[12px]">&lt;nexusiq-widget&gt;</code>, and widget
                  styles never affect the host DOM.
                </p>
                <div className="grid grid-cols-2 gap-3 pt-2">
                  <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                    <div className="text-[12px] font-semibold text-[#64748B]">PRO SLA</div>
                    <div className="mt-1 font-display text-[18px] font-bold text-[#0F172A] nx-tabular">
                      99.95%
                    </div>
                  </div>
                  <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                    <div className="text-[12px] font-semibold text-[#64748B]">ENTERPRISE SLA</div>
                    <div className="mt-1 font-display text-[18px] font-bold text-[#0F172A] nx-tabular">
                      99.99%
                    </div>
                  </div>
                </div>
              </div>

              {/* Actual <nexusiq-widget> Web Component Mount */}
              <div ref={widgetHostRef} className="mt-6 flex justify-end" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
