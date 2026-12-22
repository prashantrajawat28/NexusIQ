import React, { useEffect, useState } from 'react';
import {
  Building2,
  KeyRound,
  Plus,
  Search,
  CheckCircle2,
  ShieldCheck,
  Globe,
  Copy,
  Check,
  Trash2,
} from 'lucide-react';
import { getGovernanceData, createApiKey, revokeApiKey } from '../api';

export default function GovernancePage() {
  const [companies, setCompanies] = useState([]);
  const [apiKeys, setApiKeys] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [keyLabel, setKeyLabel] = useState('');
  const [rateLimit, setRateLimit] = useState(120);
  const [newlyMintedKey, setNewlyMintedKey] = useState(null);
  const [copiedKey, setCopiedKey] = useState(false);

  const load = async () => {
    const res = await getGovernanceData();
    setCompanies(res.companies || []);
    setApiKeys(res.apiKeys || []);
    setAuditLogs(res.auditLogs || []);
  };

  useEffect(() => {
    load();
  }, []);

  const handleMintKey = async (e) => {
    e.preventDefault();
    if (!keyLabel.trim()) return;
    const created = await createApiKey(keyLabel.trim(), rateLimit);
    if (created?.raw_key) {
      setNewlyMintedKey(created);
    }
    setKeyLabel('');
    await load();
  };

  const handleRevokeKey = async (keyId) => {
    await revokeApiKey(keyId);
    await load();
  };

  const handleCopyRawKey = () => {
    if (!newlyMintedKey?.raw_key) return;
    navigator.clipboard?.writeText(newlyMintedKey.raw_key);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 1800);
  };

  const filteredLogs = auditLogs.filter((log) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      (log.actor_email || '').toLowerCase().includes(q) ||
      (log.action || '').toLowerCase().includes(q) ||
      (log.resource || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="flex min-h-[56px] shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#FFFFFF] px-6 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Team, Workspaces &amp; Security Log
          </h1>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>Tamper-Proof Activity Log</span>
          </span>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {/* Top Split: Companies & Whitelisted Origins + SHA-256 API Keys */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Multi-Tenant Companies */}
            <section className="nx-card overflow-hidden lg:col-span-5">
              <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-[#2563EB]" />
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    Company Workspaces &amp; Allowed Websites
                  </h2>
                </div>
                <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                  {companies.length} tenants
                </span>
              </div>
              <div className="divide-y divide-[#E2E8F0]">
                {companies.map((c) => (
                  <div key={c.company_id} className="p-4">
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="font-semibold text-[#0F172A]">{c.name}</div>
                        <div className="font-mono text-[12px] text-[#64748B]">
                          {c.company_id} · {c.plan || 'Enterprise'}
                        </div>
                      </div>
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#059669]">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        <span>{c.status}</span>
                      </span>
                    </div>
                    {Array.isArray(c.websites) && c.websites.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {c.websites.map((origin) => (
                          <span
                            key={origin}
                            className="inline-flex items-center gap-1 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[12px] text-[#475569]"
                          >
                            <Globe className="h-3 w-3 text-[#64748B]" />
                            <span>{origin}</span>
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>

            {/* SHA-256 API Keys (#0F172A Display) */}
            <section className="nx-card flex flex-col overflow-hidden lg:col-span-7">
              <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-[#2563EB]" />
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    Website Widget Keys
                  </h2>
                </div>
                <span className="text-[12px] text-[#64748B]">
                  Rate-limited &amp; hashed
                </span>
              </div>

              {newlyMintedKey && (
                <div className="border-b border-[#10B981]/30 bg-[#ECFDF5] px-4 py-3">
                  <div className="mb-1.5 flex items-center justify-between gap-2 text-[12px] font-semibold text-[#065F46]">
                    <span>New API Key Created — copy it now (shown only once!)</span>
                    <button
                      type="button"
                      onClick={() => setNewlyMintedKey(null)}
                      className="font-mono text-[#64748B] hover:text-[#0F172A]"
                    >
                      Dismiss
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-2 rounded-sm bg-[#0F172A] px-3 py-2 font-mono text-[12px] text-[#34D399]">
                    <span className="truncate">{newlyMintedKey.raw_key}</span>
                    <button
                      type="button"
                      onClick={handleCopyRawKey}
                      className="inline-flex shrink-0 items-center gap-1 rounded bg-[#1E293B] px-2 py-1 text-[#F8FAFC] hover:bg-[#334155]"
                    >
                      {copiedKey ? <Check className="h-3.5 w-3.5 text-[#34D399]" /> : <Copy className="h-3.5 w-3.5" />}
                      <span>{copiedKey ? 'Copied' : 'Copy'}</span>
                    </button>
                  </div>
                </div>
              )}

              <div className="divide-y divide-[#E2E8F0]">
                {apiKeys.map((k) => {
                  const active = k.status !== 'revoked' && k.is_active !== false;
                  return (
                    <div key={k.id} className="p-4">
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-[#0F172A]">{k.label}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                              active
                                ? 'bg-[#10B981]/10 text-[#059669]'
                                : 'bg-[#F1F5F9] text-[#64748B]'
                            }`}
                          >
                            {active ? 'Active' : 'Revoked'}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[12px] text-[#475569] nx-tabular">
                            {k.rate_limit_per_minute} req/min
                          </span>
                          {active && (
                            <button
                              type="button"
                              onClick={() => handleRevokeKey(k.id)}
                              title="Revoke key"
                              className="flex h-7 w-7 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#64748B] hover:border-[#DC2626]/40 hover:text-[#DC2626]"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                      <div className="overflow-x-auto rounded-sm border border-[#1E293B] bg-[#0F172A] px-3 py-2 font-mono text-[12px]">
                        <span className="text-[#34D399]">{k.key_prefix}•••</span>
                        <span className="mx-2 text-[#475569]">|</span>
                        <span className="text-[#94A3B8]">{k.key_hash}</span>
                      </div>
                    </div>
                  );
                })}
                {apiKeys.length === 0 && (
                  <div className="p-6 text-center text-[13px] text-[#64748B]">
                    No widget API keys created yet. Mint your first key below.
                  </div>
                )}
              </div>

              <form
                onSubmit={handleMintKey}
                className="mt-auto grid grid-cols-1 gap-2 border-t border-[#E2E8F0] bg-[#F8FAFC] p-4 sm:grid-cols-12"
              >
                <input
                  type="text"
                  placeholder="Key label (e.g. Marketing Site Widget)"
                  value={keyLabel}
                  onChange={(e) => setKeyLabel(e.target.value)}
                  className="nx-input sm:col-span-6"
                />
                <input
                  type="number"
                  min={10}
                  max={1000}
                  value={rateLimit}
                  onChange={(e) => setRateLimit(e.target.value)}
                  className="nx-input font-mono sm:col-span-3"
                />
                <button type="submit" className="nx-btn-primary sm:col-span-3">
                  <Plus className="h-4 w-4" />
                  <span>Mint Key</span>
                </button>
              </form>
            </section>
          </div>

          {/* Searchable Immutable Audit Ledger */}
          <section className="nx-card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] px-4 py-3">
              <div>
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  Immutable `audit_logs` Ledger
                </h2>
                <p className="text-[12px] text-[#64748B]">
                  Records actor email, action, resource ID, and client IP across all tenant events.
                </p>
              </div>
              <div className="relative w-full sm:w-72">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#64748B]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter by actor, action, resource..."
                  className="nx-input w-full pl-9 text-[13px]"
                />
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                    <th className="px-4 py-2.5">Timestamp (UTC)</th>
                    <th className="px-4 py-2.5">Actor</th>
                    <th className="px-4 py-2.5">Action</th>
                    <th className="px-4 py-2.5">Resource</th>
                    <th className="px-4 py-2.5">Client IP</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {filteredLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-[#F8FAFC]">
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-[12px] text-[#64748B] nx-tabular">
                        {new Date(log.timestamp || log.created_at || Date.now()).toISOString().replace('T', ' ').slice(0, 19)}
                      </td>
                      <td className="px-4 py-3 font-medium text-[#0F172A]">{log.actor_email}</td>
                      <td className="px-4 py-3">
                        <span className="rounded-full border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-0.5 font-mono text-[12px] text-[#2563EB]">
                          {log.action}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-[#475569]">
                        {log.resource || log.resource_id}
                      </td>
                      <td className="px-4 py-3 font-mono text-[12px] text-[#64748B] nx-tabular">
                        {log.ip || log.ip_address || '127.0.0.1'}
                      </td>
                    </tr>
                  ))}
                  {filteredLogs.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-[#64748B]">
                        No matching audit records.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
