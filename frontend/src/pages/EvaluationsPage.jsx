import React from 'react';
import { CheckCircle2, AlertTriangle, ShieldAlert } from 'lucide-react';

const EVAL_KPIS = [
  {
    label: 'RAGAS Faithfulness',
    value: '0.974',
    target: '>= 0.95',
    status: 'pass',
  },
  {
    label: 'Context Precision@6',
    value: '0.892',
    target: '>= 0.85',
    status: 'pass',
  },
  {
    label: 'Abstention & Stitching Guard',
    value: '96.8%',
    target: '>= 95.0%',
    status: 'pass',
  },
  {
    label: 'LongMemEval 5-Axis',
    value: '92.4%',
    target: '>= 90.0%',
    status: 'pass',
  },
  {
    label: 'Self-Healed SQL Rate',
    value: '98.1%',
    target: '3-retry max',
    status: 'pass',
  },
  {
    label: 'AST Guard Blocks',
    value: '14',
    target: '0 escapes',
    status: 'pass',
  },
];

const RECONCILIATION_ROWS = [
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
  {
    invoice_id: 'INV-8860',
    po_number: 'PO-2112',
    vendor: 'Atlas Industrial Supply',
    pdf_billed: 63900.0,
    erp_po_amount: 63900.0,
    variance: 0.0,
    source_page: 'EMEA_Subsidiary_Invoices_Q3.pdf · p.19',
    status: 'matched',
  },
];

export default function EvaluationsPage() {
  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#E2E8F0] bg-[#FFFFFF] px-6">
        <div className="flex items-center gap-3">
          <h1 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Cross-Source Reconciliation &amp; CI Evaluation Suite
          </h1>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#059669]">
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>CI Run #eval_2026_12_21 Passed</span>
          </span>
        </div>
        <span className="font-mono text-[12px] text-[#64748B]">
          DuckDB Ephemeral Diff · Zero LLM Arithmetic
        </span>
      </header>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {/* Tabular KPI Strip */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            {EVAL_KPIS.map((kpi) => (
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

          {/* PDF-vs-SQL Reconciliation Diff Table */}
          <section className="nx-card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] px-4 py-3">
              <div>
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  PDF Invoice vs. PostgreSQL `purchase_orders` Reconciliation Diff
                </h2>
                <p className="text-[12px] text-[#64748B]">
                  Mode A Parallel Reconciliation: OCR-extracted JSON staged in DuckDB{' '}
                  <code className="font-mono text-[#0F172A]">temp_doc_extractions</code> joined
                  against ERP SQL.
                </p>
              </div>
              <span className="font-mono text-[12px] text-[#475569] nx-tabular">
                2 variances flagged / 4 invoices audited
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
                  {RECONCILIATION_ROWS.map((row) => (
                    <tr key={row.invoice_id} className="hover:bg-[#F8FAFC]">
                      <td className="px-4 py-3">
                        <div className="font-mono text-[13px] font-semibold text-[#0F172A]">
                          {row.invoice_id}
                        </div>
                        <div className="font-mono text-[12px] text-[#64748B]">{row.po_number}</div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-[#0F172A]">{row.vendor}</div>
                        <div className="font-mono text-[12px] text-[#64748B]">
                          {row.source_page}
                        </div>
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
        </div>
      </div>
    </div>
  );
}
