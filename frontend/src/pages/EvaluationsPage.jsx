import React, { useEffect, useState } from 'react';
import { CheckCircle2, AlertTriangle, ShieldAlert, RefreshCw, BarChart3, FileText } from 'lucide-react';
import { getEvaluationSummary, isDemoMode } from '../api';

const DEMO_KPIS = [
  { label: 'Answer Accuracy', value: '97.4%', target: 'Target >= 95%' },
  { label: 'Source Relevance', value: '89.2%', target: 'Target >= 85%' },
  { label: 'Honest "Not Found" Rate', value: '96.8%', target: 'Target >= 95%' },
  { label: 'Memory Consistency', value: '92.4%', target: 'Target >= 90%' },
  { label: 'Auto-Fixed Queries', value: '98.1%', target: 'Up to 3 retries' },
  { label: 'Unsafe Queries Blocked', value: '14', target: '0 allowed' },
];

const DEMO_RECONCILIATION_ROWS = [
  {
    invoice_id: 'INV-8841',
    po_number: 'PO-2091',
    vendor: 'Nordic Logistics GmbH',
    pdf_billed: 142500.0,
    erp_po_amount: 128250.0,
    variance: 14250.0,
    source_page: 'EMEA_Subsidiary_Invoices_Q3.pdf · p.4',
    status: 'variance_over',
  },
  {
    invoice_id: 'INV-8844',
    po_number: 'PO-2098',
    vendor: 'Helios Cloud Hardware Ltd',
    pdf_billed: 84200.0,
    erp_po_amount: 84200.0,
    variance: 0.0,
    source_page: 'EMEA_Subsidiary_Invoices_Q3.pdf · p.9',
    status: 'matched',
  },
  {
    invoice_id: 'INV-8852',
    po_number: 'PO-2104',
    vendor: 'Pacific Freight Partners',
    pdf_billed: 51800.0,
    erp_po_amount: 54000.0,
    variance: -2200.0,
    source_page: 'EMEA_Subsidiary_Invoices_Q3.pdf · p.14',
    status: 'variance_under',
  },
];

export default function EvaluationsPage() {
  const [liveSummary, setLiveSummary] = useState(null);
  const [loading, setLoading] = useState(!isDemoMode());

  const loadLive = async () => {
    if (isDemoMode()) return;
    setLoading(true);
    try {
      const data = await getEvaluationSummary();
      setLiveSummary(data);
    } catch {
      setLiveSummary(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLive();
  }, []);

  const kpis = liveSummary
    ? [
        {
          label: 'Total AI Answers',
          value: String(liveSummary.total_turns),
          target: 'Live PostgreSQL log',
        },
        {
          label: 'Verified Answers',
          value: `${liveSummary.verified_rate_pct}%`,
          target: `${liveSummary.verified_turns} verified`,
        },
        {
          label: 'Honest "Not Found"',
          value: `${liveSummary.abstention_rate_pct}%`,
          target: `${liveSummary.abstained_turns} abstained`,
        },
        {
          label: 'Safe SQL Queries',
          value: String(liveSummary.sql_queries_run),
          target: '5-gate AST passed',
        },
        {
          label: 'Charts Generated',
          value: String(liveSummary.charts_generated),
          target: 'PDF + SQL GenUI',
        },
        {
          label: 'Connected Assets',
          value: `${liveSummary.documents_ready} / ${liveSummary.datasets_connected}`,
          target: 'PDFs / Spreadsheets',
        },
      ]
    : DEMO_KPIS;

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="flex min-h-[56px] shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#FFFFFF] px-6 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Accuracy Checks &amp; Quality Audit
          </h1>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>{liveSummary ? 'Live Workspace Telemetry' : 'Demo Benchmark Mode'}</span>
          </span>
        </div>
        {!isDemoMode() && (
          <button
            type="button"
            onClick={loadLive}
            disabled={loading}
            className="nx-btn-secondary h-8 px-3 text-[12px]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        )}
      </header>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {/* Tabular KPI Strip */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            {kpis.map((kpi) => (
              <div key={kpi.label} className="nx-card p-4">
                <div className="text-[12px] font-medium text-[#64748B]">{kpi.label}</div>
                <div className="mt-2 font-display text-[28px] font-bold leading-[34px] tracking-[-0.025em] text-[#0F172A] nx-tabular">
                  {kpi.value}
                </div>
                <div className="mt-2 flex items-center justify-between border-t border-[#E2E8F0] pt-2 font-mono text-[12px]">
                  <span className="text-[#64748B]">{kpi.target}</span>
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#059669]" />
                </div>
              </div>
            ))}
          </section>

          {/* Live Recent Answers Audit Table OR Demo Invoice Reconciliation */}
          {liveSummary ? (
            <section className="nx-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
                <div>
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    Recent AI Answers &amp; Fact-Check Log
                  </h2>
                  <p className="text-[12px] text-[#64748B]">
                    Live history of questions asked in this workspace, which AI agent answered,
                    and whether fact-checking verified or safely abstained.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 font-mono text-[12px] text-[#475569]">
                  <span>Docs: {liveSummary.route_breakdown?.documents || 0}</span>
                  <span>·</span>
                  <span>SQL: {liveSummary.route_breakdown?.database || 0}</span>
                  <span>·</span>
                  <span>Multi-Hop: {liveSummary.route_breakdown?.both || 0}</span>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                      <th className="px-4 py-2.5">Question</th>
                      <th className="px-4 py-2.5">Agent Route</th>
                      <th className="px-4 py-2.5">Proof / Visuals</th>
                      <th className="px-4 py-2.5">Fact-Check Status</th>
                      <th className="px-4 py-2.5 text-right">Time (UTC)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {liveSummary.recent_turns.map((turn) => (
                      <tr key={turn.id} className="hover:bg-[#F8FAFC]">
                        <td className="max-w-md px-4 py-3">
                          <div className="truncate font-medium text-[#0F172A]">{turn.question}</div>
                          <div className="mt-0.5 truncate text-[12px] text-[#64748B]">
                            {turn.answer_preview}
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <span className="rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 font-mono text-[12px] text-[#0F172A]">
                            {turn.route}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <div className="flex items-center gap-2 text-[12px] text-[#475569]">
                            {turn.citations_count > 0 && (
                              <span className="inline-flex items-center gap-1">
                                <FileText className="h-3.5 w-3.5 text-[#2563EB]" />
                                {turn.citations_count} pages
                              </span>
                            )}
                            {turn.has_chart && (
                              <span className="inline-flex items-center gap-1 text-[#059669]">
                                <BarChart3 className="h-3.5 w-3.5" />
                                Chart
                              </span>
                            )}
                            {turn.citations_count === 0 && !turn.has_chart && !turn.has_sql && (
                              <span className="text-[#94A3B8]">—</span>
                            )}
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          {turn.abstained ? (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#D97706]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#D97706]">
                              <AlertTriangle className="h-3.5 w-3.5" />
                              <span>Not Found (Safe)</span>
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              <span>Verified</span>
                            </span>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-right font-mono text-[12px] text-[#64748B] nx-tabular">
                          {new Date(turn.created_at).toISOString().replace('T', ' ').slice(0, 19)}
                        </td>
                      </tr>
                    ))}
                    {liveSummary.recent_turns.length === 0 && (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-[#64748B]">
                          No questions asked yet. Try asking a question in Ask AI and refresh!
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          ) : (
            <section className="nx-card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
                <div>
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    PDF Invoices vs. Purchase Orders Comparison (Demo)
                  </h2>
                  <p className="text-[12px] text-[#64748B]">
                    Automatically compares billed totals from uploaded PDF invoices against your
                    purchase order records to flag overcharges or undercharges.
                  </p>
                </div>
                <span className="font-mono text-[12px] text-[#475569] nx-tabular">
                  2 variances flagged / 3 invoices audited
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[14px]">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                      <th className="px-4 py-2.5">Invoice / PO</th>
                      <th className="px-4 py-2.5">Vendor</th>
                      <th className="px-4 py-2.5 text-right">PDF Billed (USD)</th>
                      <th className="px-4 py-2.5 text-right">ERP PO (USD)</th>
                      <th className="px-4 py-2.5 text-right">Variance</th>
                      <th className="px-4 py-2.5">Audit Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {DEMO_RECONCILIATION_ROWS.map((row) => (
                      <tr key={row.invoice_id} className="hover:bg-[#F8FAFC]">
                        <td className="px-4 py-3">
                          <div className="font-mono text-[13px] font-semibold text-[#0F172A]">
                            {row.invoice_id}
                          </div>
                          <div className="font-mono text-[12px] text-[#64748B]">{row.po_number}</div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-medium text-[#0F172A]">{row.vendor}</div>
                          <div className="font-mono text-[12px] text-[#64748B]">{row.source_page}</div>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-[13px] text-[#0F172A] nx-tabular">
                          ${row.pdf_billed.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-[13px] text-[#0F172A] nx-tabular">
                          ${row.erp_po_amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-[13px] font-semibold nx-tabular">
                          {row.variance === 0 ? (
                            <span className="text-[#059669]">$0.00</span>
                          ) : row.variance > 0 ? (
                            <span className="text-[#DC2626]">
                              +${row.variance.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                            </span>
                          ) : (
                            <span className="text-[#D97706]">
                              -${Math.abs(row.variance).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {row.status === 'matched' && (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#059669]">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              <span>Reconciled</span>
                            </span>
                          )}
                          {row.status === 'variance_over' && (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#DC2626]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#DC2626]">
                              <ShieldAlert className="h-3.5 w-3.5" />
                              <span>Overbilled</span>
                            </span>
                          )}
                          {row.status === 'variance_under' && (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#D97706]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#D97706]">
                              <AlertTriangle className="h-3.5 w-3.5" />
                              <span>Credit Delta</span>
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
