import React, { useState } from 'react';
import {
  MessageSquareText,
  FileText,
  Database,
  Code2,
  BarChart3,
  ShieldCheck,
  LogOut,
  Building2,
  Menu,
  X,
} from 'lucide-react';
import { getVisibleNavItems, ROLE_LABELS } from '../permissions';

const ICON_MAP = {
  chat: MessageSquareText,
  documents: FileText,
  sources: Database,
  widget: Code2,
  evaluations: BarChart3,
  governance: ShieldCheck,
};

export default function AppLayout({
  user,
  activeScreen,
  onNavigate,
  onLogout,
  demoMode,
  children,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navItems = getVisibleNavItems(user);
  const sections = ['Main', 'Share', 'Admin'];

  const handleNavClick = (id) => {
    onNavigate(id);
    setMobileMenuOpen(false);
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#F8FAFC] text-[#0F172A]">
      {/* Mobile Sidebar Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-30 bg-[#0F172A]/40 backdrop-blur-[2px] md:hidden"
          onClick={() => setMobileMenuOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Navigation Rail (240px desktop, slide-over drawer on mobile) */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-full w-[240px] shrink-0 flex-col border-r border-[#E2E8F0] bg-[#F8FAFC] transition-transform duration-150 md:static md:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Brand Header */}
        <div className="flex h-14 items-center justify-between border-b border-[#E2E8F0] px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-sm bg-[#0F172A] font-display text-[13px] font-bold text-white">
              NX
            </div>
            <div className="leading-tight">
              <div className="font-display text-[15px] font-bold tracking-[-0.02em] text-[#0F172A]">
                NexusIQ
              </div>
              <div className="text-[12px] text-[#64748B]">Company AI</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation"
            className="flex h-8 w-8 items-center justify-center rounded-sm text-[#475569] hover:bg-[#F1F5F9] md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Active Workspace Badge */}
        <div className="border-b border-[#E2E8F0] px-3 py-2.5">
          <div className="flex items-center justify-between rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-2">
            <div className="flex min-w-0 items-center gap-2">
              <Building2 className="h-4 w-4 shrink-0 text-[#475569]" />
              <div className="min-w-0">
                <div className="truncate text-[13px] font-medium text-[#0F172A]">
                  {user?.company_id || 'nexusiq-default'}
                </div>
                <div className="text-[12px] text-[#64748B]">Private Workspace</div>
              </div>
            </div>
            <span className="h-2 w-2 shrink-0 rounded-full bg-[#10B981]" title="Connected" />
          </div>
        </div>

        {/* RBAC-Filtered Navigation */}
        <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Primary">
          {sections.map((section) => {
            const items = navItems.filter((item) => item.section === section);
            if (items.length === 0) return null;
            return (
              <div key={section} className="mb-4">
                <div className="px-3 pb-1.5 text-[12px] font-semibold uppercase tracking-[0.04em] text-[#64748B]">
                  {section}
                </div>
                <div className="space-y-0.5">
                  {items.map((item) => {
                    const Icon = ICON_MAP[item.id] || MessageSquareText;
                    const active = activeScreen === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleNavClick(item.id)}
                        className={`relative flex w-full items-center gap-2.5 rounded-sm px-3 py-2 text-left text-[13px] transition-colors ${
                          active
                            ? 'bg-[#FFFFFF] font-semibold text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.04)]'
                            : 'font-medium text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]'
                        }`}
                      >
                        {active && (
                          <span
                            className="absolute bottom-1 left-0 top-1 w-[2px] rounded-full bg-[#2563EB]"
                            aria-hidden="true"
                          />
                        )}
                        <Icon
                          className={`h-4 w-4 shrink-0 ${
                            active ? 'text-[#2563EB]' : 'text-[#64748B]'
                          }`}
                        />
                        <span className="truncate">{item.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        {/* User Profile Footer */}
        <div className="border-t border-[#E2E8F0] bg-[#FFFFFF] p-3">
          {demoMode && (
            <div className="mb-2 flex items-center justify-between rounded-sm border border-[#E2E8F0] bg-[#F1F5F9] px-2.5 py-1 text-[12px] font-medium text-[#475569]">
              <span>Demo Sandbox</span>
              <span className="font-mono text-[12px] text-[#059669]">LOCAL</span>
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#E2E8F0] bg-[#F1F5F9] font-display text-[12px] font-semibold text-[#0F172A]">
                {(user?.full_name || user?.email || 'U')
                  .split(' ')
                  .map((p) => p[0])
                  .join('')
                  .slice(0, 2)
                  .toUpperCase()}
              </div>
              <div className="min-w-0">
                <div className="truncate text-[13px] font-medium text-[#0F172A]">
                  {user?.full_name || 'Operator'}
                </div>
                <div className="truncate text-[12px] text-[#64748B]">
                  {ROLE_LABELS[user?.role] || user?.role || 'Viewer'}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={onLogout}
              title="Sign out"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] text-[#475569] transition-colors hover:bg-[#F1F5F9] hover:text-[#0F172A]"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Viewport-Locked Workspace */}
      <main className="flex min-w-0 flex-1 flex-col overflow-hidden bg-[#F8FAFC]">
        {/* Mobile Top Bar */}
        <div className="flex h-12 shrink-0 items-center justify-between border-b border-[#E2E8F0] bg-[#FFFFFF] px-4 md:hidden">
          <button
            type="button"
            onClick={() => setMobileMenuOpen(true)}
            aria-label="Open menu"
            className="flex h-9 w-9 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#0F172A]"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="font-display text-[15px] font-semibold text-[#0F172A]">NexusIQ</span>
          <span className="w-9" />
        </div>
        {children}
      </main>
    </div>
  );
}
