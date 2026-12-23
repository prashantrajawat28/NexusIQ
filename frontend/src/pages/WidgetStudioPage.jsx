import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Copy,
  Check,
  ShieldCheck,
  Code2,
  MessageSquare,
  Globe,
  CheckCircle2,
  Save,
  Sparkles,
  AlertCircle,
} from 'lucide-react';
import { getWidgetConfig, saveWidgetConfig } from '../api';

const BRAND_SWATCHES = [
  { name: 'Cobalt', hex: '#2563EB' },
  { name: 'Indigo', hex: '#6366F1' },
  { name: 'Emerald', hex: '#10B981' },
  { name: 'Amber', hex: '#D97706' },
  { name: 'Rose', hex: '#E11D48' },
];

const LAUNCHER_ICONS = [
  { id: 'orb', label: 'AI Orb' },
  { id: 'chat', label: 'Chat' },
  { id: 'sparkle', label: 'Sparkle' },
  { id: 'help', label: 'Help' },
];

const THEMES = [
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
  { id: 'auto', label: 'Auto' },
];

const POSITIONS = [
  { id: 'right', label: 'Bottom Right' },
  { id: 'left', label: 'Bottom Left' },
];

const DEFAULT_API_BASE = 'https://nexusiq-api-9sr1.onrender.com';

export default function WidgetStudioPage({ user }) {
  const [activeSubTab, setActiveSubTab] = useState('widget');
  const [botName, setBotName] = useState('StudyNotion AI Helper');
  const [welcomeMsg, setWelcomeMsg] = useState(
    'Hi! Ask me anything about courses, policies, or support.'
  );
  const [primaryColor, setPrimaryColor] = useState('#2563EB');
  const [theme, setTheme] = useState('light');
  const [position, setPosition] = useState('right');
  const [launcherIcon, setLauncherIcon] = useState('orb');
  const [avatarUrl, setAvatarUrl] = useState('');
  const [autoOpen, setAutoOpen] = useState(false);
  const [startersText, setStartersText] = useState(
    'How many sick leaves are allowed?\nWhat documents are needed for leave?'
  );
  const [scopes, setScopes] = useState({
    documents: true,
    conversation: true,
    database: false,
  });

  const [loadingCfg, setLoadingCfg] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState(null);
  const [saveError, setSaveError] = useState(null);
  const [copied, setCopied] = useState(false);
  const widgetHostRef = useRef(null);

  const starterQuestions = useMemo(
    () =>
      startersText
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .slice(0, 4),
    [startersText]
  );

  const liveConfig = useMemo(
    () => ({
      branding: {
        bot_name: botName.trim() || 'NexusIQ Assistant',
        primary_color: primaryColor,
        theme,
        position,
        launcher_icon: launcherIcon,
        avatar_url: avatarUrl.trim(),
      },
      behavior: {
        welcome_message: welcomeMsg.trim() || 'Hi! How can I help you today?',
        starter_questions: starterQuestions,
        auto_open: autoOpen,
      },
    }),
    [botName, primaryColor, theme, position, launcherIcon, avatarUrl, welcomeMsg, starterQuestions, autoOpen]
  );

  // Load saved tenant widget config from PostgreSQL on mount
  useEffect(() => {
    let active = true;
    getWidgetConfig()
      .then((cfg) => {
        if (!active || !cfg) return;
        const b = cfg.branding || {};
        const h = cfg.behavior || {};
        const s = cfg.agent_scope || {};
        if (b.bot_name) setBotName(b.bot_name);
        if (b.primary_color) setPrimaryColor(b.primary_color);
        if (b.theme) setTheme(b.theme);
        if (b.position) setPosition(b.position);
        if (b.launcher_icon) setLauncherIcon(b.launcher_icon);
        if (typeof b.avatar_url === 'string') setAvatarUrl(b.avatar_url);
        if (h.welcome_message) setWelcomeMsg(h.welcome_message);
        if (Array.isArray(h.starter_questions) && h.starter_questions.length > 0) {
          setStartersText(h.starter_questions.join('\n'));
        }
        if (typeof h.auto_open === 'boolean') setAutoOpen(h.auto_open);
        if (Array.isArray(s.allowed_routes)) {
          setScopes({
            documents: s.allowed_routes.includes('documents'),
            conversation: s.allowed_routes.includes('conversation'),
            database: s.allowed_routes.includes('database'),
          });
        }
      })
      .catch(() => {
        // Keep friendly defaults if backend has no saved config yet
      })
      .finally(() => {
        if (active) setLoadingCfg(false);
      });
    return () => {
      active = false;
    };
  }, []);

  // Load standalone Shadow DOM Web Component script once for live sandbox preview
  useEffect(() => {
    const syncWidget = () => {
      const host = widgetHostRef.current;
      if (!host) return;
      let el = host.querySelector('nexusiq-widget');
      if (!el) {
        el = document.createElement('nexusiq-widget');
        el.setAttribute('preview', '');
        el.setAttribute('demo-mode', 'true');
        el.setAttribute('data-key', 'nx_live_preview');
        host.appendChild(el);
      }
      if (typeof el.setConfig === 'function') {
        el.setConfig(liveConfig);
      }
    };

    if (!customElements.get('nexusiq-widget')) {
      const existing = document.querySelector('script[data-nexusiq-preview]');
      if (!existing) {
        const script = document.createElement('script');
        script.src = '/widget.v2.js';
        script.async = true;
        script.dataset.nexusiqPreview = '1';
        script.onload = syncWidget;
        document.head.appendChild(script);
      } else {
        existing.addEventListener('load', syncWidget, { once: true });
      }
    } else {
      syncWidget();
    }
  }, [liveConfig]);

  const handleSave = async () => {
    setSaving(true);
    setSaveError(null);
    setSaveMessage(null);
    try {
      const allowedRoutes = Object.entries(scopes)
        .filter(([, enabled]) => enabled)
        .map(([route]) => route);
      await saveWidgetConfig({
        branding: liveConfig.branding,
        behavior: liveConfig.behavior,
        agent_scope: {
          allowed_routes: allowedRoutes.length > 0 ? allowedRoutes : ['conversation', 'documents'],
        },
      });
      setSaveMessage('Saved! Every website using your widget will auto-update on next load.');
      setTimeout(() => setSaveMessage(null), 5000);
    } catch (err) {
      setSaveError(err.message || 'Could not save widget settings.');
    } finally {
      setSaving(false);
    }
  };

  const embedSnippet = `<script src="${DEFAULT_API_BASE}/external/widget.js" defer></script>
<nexusiq-widget
  data-key="nx_live_YOUR_API_KEY"
  api-base="${DEFAULT_API_BASE}"
></nexusiq-widget>`;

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
            Website Chat Widget &amp; Channels
          </h1>
          <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-[#10B981]/30 bg-[#10B981]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>Privacy Lock: Public docs only</span>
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
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    Live White-Label Customizer
                  </h2>
                  <p className="mt-1 text-[13px] text-[#64748B]">
                    Edit your widget look &amp; starter prompts here, click{' '}
                    <strong className="text-[#0F172A]">Save</strong>, and embedded sites update
                    automatically—no HTML edits needed.
                  </p>
                </div>
              </div>

              {saveMessage && (
                <div className="flex items-start gap-2 rounded-md border border-[#10B981]/30 bg-[#10B981]/10 px-3 py-2.5 text-[13px] text-[#047857]">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{saveMessage}</span>
                </div>
              )}
              {saveError && (
                <div className="flex items-start gap-2 rounded-md border border-[#DC2626]/30 bg-[#DC2626]/5 px-3 py-2.5 text-[13px] text-[#DC2626]">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{saveError}</span>
                </div>
              )}

              <div className="space-y-4">
                <div>
                  <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                    Bot Display Name
                  </label>
                  <input
                    type="text"
                    value={botName}
                    onChange={(e) => setBotName(e.target.value)}
                    disabled={loadingCfg}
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
                    disabled={loadingCfg}
                    className="nx-input h-auto w-full py-2"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                    Starter Question Chips{' '}
                    <span className="font-normal text-[#64748B]">(one per line, up to 4)</span>
                  </label>
                  <textarea
                    rows={3}
                    value={startersText}
                    onChange={(e) => setStartersText(e.target.value)}
                    disabled={loadingCfg}
                    placeholder="How many sick leaves are allowed?&#10;What is our refund policy?"
                    className="nx-input h-auto w-full py-2"
                  />
                </div>

                {/* Brand Color Swatches + Custom Picker */}
                <div>
                  <label className="mb-2 block text-[13px] font-medium text-[#0F172A]">
                    Brand Primary Color
                  </label>
                  <div className="flex flex-wrap items-center gap-2">
                    {BRAND_SWATCHES.map((swatch) => {
                      const active = primaryColor.toLowerCase() === swatch.hex.toLowerCase();
                      return (
                        <button
                          key={swatch.hex}
                          type="button"
                          onClick={() => setPrimaryColor(swatch.hex)}
                          className={`inline-flex items-center gap-1.5 rounded-sm border px-2.5 py-1.5 text-[12px] font-medium transition-colors ${
                            active
                              ? 'border-[#0F172A] bg-[#F1F5F9] text-[#0F172A]'
                              : 'border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]'
                          }`}
                        >
                          <span
                            className="h-3 w-3 rounded-full"
                            style={{ backgroundColor: swatch.hex }}
                          />
                          <span>{swatch.name}</span>
                        </button>
                      );
                    })}
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-1 text-[12px] font-mono text-[#475569] hover:bg-[#F8FAFC]">
                      <input
                        type="color"
                        value={primaryColor}
                        onChange={(e) => setPrimaryColor(e.target.value)}
                        className="h-4 w-4 cursor-pointer border-0 bg-transparent p-0"
                        aria-label="Custom brand color"
                      />
                      <span>{primaryColor.toUpperCase()}</span>
                    </label>
                  </div>
                </div>

                {/* Theme & Position */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                      Widget Theme
                    </label>
                    <div className="grid grid-cols-3 gap-1 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] p-1">
                      {THEMES.map((t) => (
                        <button
                          key={t.id}
                          type="button"
                          onClick={() => setTheme(t.id)}
                          className={`rounded-sm py-1.5 text-[12px] font-medium ${
                            theme === t.id
                              ? 'bg-[#FFFFFF] text-[#0F172A] shadow-sm'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          {t.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                      Screen Position
                    </label>
                    <div className="grid grid-cols-2 gap-1 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] p-1">
                      {POSITIONS.map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() => setPosition(p.id)}
                          className={`rounded-sm py-1.5 text-[12px] font-medium ${
                            position === p.id
                              ? 'bg-[#FFFFFF] text-[#0F172A] shadow-sm'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          {p.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Launcher Icon */}
                <div>
                  <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                    Floating Launcher Icon
                  </label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {LAUNCHER_ICONS.map((ic) => (
                      <button
                        key={ic.id}
                        type="button"
                        onClick={() => setLauncherIcon(ic.id)}
                        className={`inline-flex items-center justify-center gap-1 rounded-sm border py-2 text-[12px] font-medium transition-colors ${
                          launcherIcon === ic.id
                            ? 'border-[#0F172A] bg-[#0F172A] text-white'
                            : 'border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] hover:bg-[#F8FAFC]'
                        }`}
                      >
                        {ic.id === 'orb' && <Sparkles className="h-3.5 w-3.5" />}
                        <span>{ic.label}</span>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Custom Avatar URL + Auto Open */}
                <div>
                  <label className="mb-1.5 block text-[13px] font-medium text-[#0F172A]">
                    Custom Avatar URL{' '}
                    <span className="font-normal text-[#64748B]">(optional HTTPS logo)</span>
                  </label>
                  <input
                    type="url"
                    value={avatarUrl}
                    onChange={(e) => setAvatarUrl(e.target.value)}
                    placeholder="Leave blank to use the animated AI Orb"
                    className="nx-input w-full"
                  />
                </div>

                <label className="flex cursor-pointer items-center justify-between rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2.5 text-[13px]">
                  <div>
                    <div className="font-medium text-[#0F172A]">Auto-open once on desktop</div>
                    <div className="text-[12px] text-[#64748B]">
                      Gently opens the chat box after 1.5s on a visitor&apos;s first page load
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={autoOpen}
                    onChange={(e) => setAutoOpen(e.target.checked)}
                    className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB]"
                  />
                </label>

                {/* Allowed Agent Scopes */}
                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
                  <div className="mb-2 text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                    Allowed External Agent Scopes
                  </div>
                  <div className="space-y-2">
                    {[
                      { id: 'documents', label: 'Public Docs RAG (Company-Wide Only)' },
                      { id: 'conversation', label: 'General Helpful Conversation' },
                      { id: 'database', label: 'Public Read-Only SQL Tables' },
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

                {/* Primary Save Button */}
                <button
                  type="button"
                  onClick={handleSave}
                  disabled={saving || loadingCfg}
                  className="nx-btn-primary inline-flex w-full items-center justify-center gap-2 py-2.5 text-[13px]"
                >
                  <Save className="h-4 w-4" />
                  <span>{saving ? 'Saving to Cloud...' : 'Save to Live Websites'}</span>
                </button>
              </div>

              {/* 2-Line Shadow DOM Embed Snippet (#0F172A) */}
              <div className="overflow-hidden rounded-md border border-[#1E293B] bg-[#0F172A]">
                <div className="flex items-center justify-between border-b border-[#1E293B] px-3.5 py-2">
                  <div className="flex items-center gap-2 font-mono text-[12px] text-[#94A3B8]">
                    <Code2 className="h-3.5 w-3.5 text-[#38BDF8]" />
                    <span>2-Line Shadow DOM Embed</span>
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
                        <span>Copy Snippet</span>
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

        {/* Right Pane: Live Host Site Sandbox with <nexusiq-widget preview> */}
        <div className="flex flex-col overflow-hidden bg-[#F8FAFC] p-6 lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[13px] font-medium text-[#475569]">
              <Globe className="h-4 w-4 text-[#64748B]" />
              <span>Live Interactive Preview ({user?.company_id || 'nexusiq-default'})</span>
            </div>
            <span className="font-mono text-[12px] text-[#64748B]">
              Shadow DOM Isolated · Real-Time Updates
            </span>
          </div>

          <div className="relative flex min-h-[560px] flex-1 flex-col overflow-hidden rounded-md border border-[#CBD5E1] bg-[#FFFFFF] shadow-[0_8px_24px_-4px_rgba(15,23,42,0.08)]">
            {/* Mock Browser Chrome */}
            <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F1F5F9] px-4 py-2">
              <div className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" />
                <span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" />
                <span className="h-2.5 w-2.5 rounded-full bg-[#CBD5E1]" />
              </div>
              <div className="rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-0.5 font-mono text-[12px] text-[#475569]">
                https://your-client-website.com
              </div>
              <div className="font-mono text-[12px] text-[#64748B]">TLS 1.3</div>
            </div>

            {/* Mock Host Storefront Body + Embedded Shadow DOM Widget */}
            <div
              ref={widgetHostRef}
              className="relative flex-1 overflow-hidden bg-gradient-to-br from-[#F8FAFC] to-[#EEF2FF] p-6"
            >
              <div className="max-w-sm space-y-3">
                <span className="font-mono text-[12px] uppercase tracking-wider text-[#64748B]">
                  Host Website Preview
                </span>
                <h3 className="font-display text-[22px] font-bold text-[#0F172A]">
                  Your Client&apos;s Website
                </h3>
                <p className="text-[13px] leading-[21px] text-[#475569]">
                  Every color, theme, icon, avatar, and starter question you change on the left
                  updates this live Shadow DOM widget instantly. Try clicking a starter chip or
                  minimizing the panel!
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
