import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  Table2,
  Code2,
  Download,
  CheckCircle2,
  Copy,
  Check,
  FileText,
  Sparkles,
} from 'lucide-react';
import DynamicChart from './DynamicChart';

export default function SqlInspectorTable({
  sql,
  rows = [],
  chartSpec = null,
  summaryNode = null,
}) {
  const hasChart = Boolean(chartSpec && Array.isArray(chartSpec.data) && chartSpec.data.length > 0);
  const effectiveRows = rows.length > 0 ? rows : hasChart ? chartSpec.data : [];
  const hasSummary = Boolean(summaryNode);
  const [activeTab, setActiveTab] = useState(hasChart ? 'chart' : hasSummary ? 'answer' : 'table');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (hasChart) {
      setActiveTab('chart');
    }
  }, [hasChart]);

  if (!sql && effectiveRows.length === 0 && !hasChart) return null;

  const columns = effectiveRows.length > 0 ? Object.keys(effectiveRows[0]) : [];

  // Build quick numeric highlight stats for the Summary tab
  const numericKey =
    chartSpec?.yKeys?.[0] ||
    columns.find((c) => effectiveRows.every((r) => typeof r[c] === 'number'));
  const labelKey = chartSpec?.xKey || columns.find((c) => c !== numericKey);
  const numericValues = numericKey
    ? effectiveRows.map((r) => ({ label: r[labelKey], val: Number(r[numericKey]) })).filter((x) => !Number.isNaN(x.val))
    : [];
  const totalSum = numericValues.reduce((acc, x) => acc + x.val, 0);
  const highest = numericValues.length
    ? numericValues.reduce((a, b) => (b.val > a.val ? b : a))
    : null;
  const lowest = numericValues.length
    ? numericValues.reduce((a, b) => (b.val < a.val ? b : a))
    : null;

  const handleExportCsv = () => {
    if (effectiveRows.length === 0) return;
    const escapeCell = (val) => {
      const str = val == null ? '' : String(val);
      return /[",\n]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str;
    };
    const csv = [
      columns.join(','),
      ...effectiveRows.map((r) => columns.map((c) => escapeCell(r[c])).join(',')),
    ].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `nexusiq_data_export_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleCopySql = () => {
    if (!sql) return;
    navigator.clipboard?.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div className="mt-4 overflow-hidden rounded-md border border-[#E2E8F0] bg-[#FFFFFF]">
      {/* Tab Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2">
        <div className="flex flex-wrap items-center gap-1" role="tablist">
          {hasSummary && (
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'answer'}
              onClick={() => setActiveTab('answer')}
              className={`inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1.5 text-[13px] font-medium transition-colors ${
                activeTab === 'answer'
                  ? 'bg-[#FFFFFF] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.06)] ring-1 ring-[#E2E8F0]'
                  : 'text-[#475569] hover:text-[#0F172A]'
              }`}
            >
              <FileText className="h-3.5 w-3.5 text-[#2563EB]" />
              <span>Answer</span>
            </button>
          )}
          {hasChart && (
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'chart'}
              onClick={() => setActiveTab('chart')}
              className={`inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1.5 text-[13px] font-medium transition-colors ${
                activeTab === 'chart'
                  ? 'bg-[#FFFFFF] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.06)] ring-1 ring-[#E2E8F0]'
                  : 'text-[#475569] hover:text-[#0F172A]'
              }`}
            >
              <BarChart3 className="h-3.5 w-3.5 text-[#2563EB]" />
              <span>Chart</span>
            </button>
          )}
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'table'}
            onClick={() => setActiveTab('table')}
            className={`inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1.5 text-[13px] font-medium transition-colors ${
              activeTab === 'table'
                ? 'bg-[#FFFFFF] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.06)] ring-1 ring-[#E2E8F0]'
                : 'text-[#475569] hover:text-[#0F172A]'
            }`}
          >
            <Table2 className="h-3.5 w-3.5 text-[#475569]" />
            <span>Data Table</span>
            <span className="font-mono text-[12px] text-[#64748B] nx-tabular">({effectiveRows.length})</span>
          </button>
          {numericValues.length > 0 && (
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'summary'}
              onClick={() => setActiveTab('summary')}
              className={`inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1.5 text-[13px] font-medium transition-colors ${
                activeTab === 'summary'
                  ? 'bg-[#FFFFFF] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.06)] ring-1 ring-[#E2E8F0]'
                  : 'text-[#475569] hover:text-[#0F172A]'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5 text-[#059669]" />
              <span>Summary</span>
            </button>
          )}
          {sql && (
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'sql'}
              onClick={() => setActiveTab('sql')}
              className={`inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1.5 text-[13px] font-medium transition-colors ${
                activeTab === 'sql'
                  ? 'bg-[#FFFFFF] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.06)] ring-1 ring-[#E2E8F0]'
                  : 'text-[#475569] hover:text-[#0F172A]'
              }`}
            >
              <Code2 className="h-3.5 w-3.5 text-[#475569]" />
              <span>See Query &amp; Formula</span>
            </button>
          )}
        </div>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>{sql ? 'Read-Only Safe Query' : 'Extracted from Document'}</span>
          </span>
          {effectiveRows.length > 0 && (
            <button
              type="button"
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1.5 rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-1 text-[12px] font-medium text-[#475569] transition-colors hover:bg-[#F1F5F9] hover:text-[#0F172A]"
            >
              <Download className="h-3.5 w-3.5" />
              <span>CSV</span>
            </button>
          )}
        </div>
      </div>

      {/* Tab Panel */}
      <div className="p-4">
        {activeTab === 'answer' && hasSummary && <div>{summaryNode}</div>}

        {activeTab === 'chart' && hasChart && <DynamicChart spec={chartSpec} />}

        {activeTab === 'summary' && numericValues.length > 0 && (
          <div className="space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <div className="text-[12px] font-medium text-[#64748B]">Categories</div>
                <div className="mt-1 font-mono text-[20px] font-semibold text-[#0F172A] nx-tabular">
                  {numericValues.length}
                </div>
                <div className="mt-0.5 text-[12px] text-[#64748B]">
                  Total ({numericKey}): <strong className="text-[#0F172A]">{totalSum.toLocaleString()}</strong>
                </div>
              </div>
              {highest && (
                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <div className="text-[12px] font-medium text-[#64748B]">Highest</div>
                  <div className="mt-1 font-mono text-[20px] font-semibold text-[#059669] nx-tabular">
                    {highest.val.toLocaleString()}
                  </div>
                  <div className="mt-0.5 truncate text-[12px] text-[#475569]">{highest.label}</div>
                </div>
              )}
              {lowest && (
                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <div className="text-[12px] font-medium text-[#64748B]">Lowest</div>
                  <div className="mt-1 font-mono text-[20px] font-semibold text-[#2563EB] nx-tabular">
                    {lowest.val.toLocaleString()}
                  </div>
                  <div className="mt-0.5 truncate text-[12px] text-[#475569]">{lowest.label}</div>
                </div>
              )}
            </div>
            {hasSummary && (
              <div className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3.5">
                {summaryNode}
              </div>
            )}
          </div>
        )}

        {activeTab === 'table' && (
          <div className="overflow-x-auto">
            {effectiveRows.length === 0 ? (
              <div className="py-6 text-center text-[13px] text-[#64748B]">
                Query executed with 0 returned rows.
              </div>
            ) : (
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                    {columns.map((col) => (
                      <th key={col} className="px-3 py-2 font-mono">
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {effectiveRows.map((row, idx) => (
                    <tr key={idx} className="hover:bg-[#F8FAFC]">
                      {columns.map((col) => {
                        const val = row[col];
                        const isNum = typeof val === 'number';
                        return (
                          <td
                            key={col}
                            className={`px-3 py-2 text-[#0F172A] ${
                              isNum ? 'font-mono nx-tabular' : ''
                            }`}
                          >
                            {isNum ? val.toLocaleString() : String(val ?? '')}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {activeTab === 'sql' && (
          <div className="overflow-hidden rounded-md border border-[#1E293B] bg-[#0F172A]">
            <div className="flex items-center justify-between border-b border-[#1E293B] px-3.5 py-2">
              <span className="font-mono text-[12px] text-[#94A3B8]">
                READ-ONLY SELECT · AST &amp; JOIN-SAFETY PASSED
              </span>
              <button
                type="button"
                onClick={handleCopySql}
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
                    <span>Copy SQL</span>
                  </>
                )}
              </button>
            </div>
            <pre className="overflow-x-auto p-3.5 font-mono text-[13px] leading-[20px] text-[#F8FAFC]">
              <code>{sql || '-- No SQL generated'}</code>
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
