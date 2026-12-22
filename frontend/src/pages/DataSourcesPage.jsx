import React, { useEffect, useRef, useState } from 'react';
import {
  Database,
  FileSpreadsheet,
  Webhook,
  Cpu,
  Plus,
  Trash2,
  CheckCircle2,
  Lock,
  BookOpen,
} from 'lucide-react';
import {
  listSources,
  connectSqlSource,
  uploadSpreadsheetSource,
  deleteSource,
  createSourceAlias,
  deleteSourceAlias,
} from '../api';

export default function DataSourcesPage() {
  const [sources, setSources] = useState([]);
  const [aliases, setAliases] = useState([]);
  const [sqlForm, setSqlForm] = useState({
    name: '',
    dialect: 'postgresql',
    connection_uri: '',
  });
  const [aliasForm, setAliasForm] = useState({
    alias: '',
    table_or_operation: '',
    expression: '',
    description: '',
  });
  const [statusBanner, setStatusBanner] = useState(null);
  const sheetRef = useRef(null);

  const load = async () => {
    const res = await listSources();
    setSources(res.sources || []);
    setAliases(res.aliases || []);
  };

  useEffect(() => {
    load();
  }, []);

  const handleConnectSql = async (e) => {
    e.preventDefault();
    if (!sqlForm.name.trim()) return;
    await connectSqlSource(sqlForm);
    setSqlForm({ name: '', dialect: 'postgresql', connection_uri: '' });
    setStatusBanner('Database connected safely (read-only & encrypted).');
    await load();
  };

  const handleSpreadsheetUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    await uploadSpreadsheetSource(file);
    setStatusBanner(`Uploaded ${file.name} — ready to query and chart in Ask AI.`);
    e.target.value = '';
    await load();
  };

  const handleAddAlias = async (e) => {
    e.preventDefault();
    if (!aliasForm.alias.trim() || !aliasForm.expression.trim()) return;
    await createSourceAlias({
      ...aliasForm,
      source_id: sources[0]?.source_id || 'src_pg_erp',
    });
    setAliasForm({ alias: '', table_or_operation: '', expression: '', description: '' });
    await load();
  };

  const handleRemoveAlias = async (id) => {
    await deleteSourceAlias(id);
    setAliases((prev) => prev.filter((a) => a.id !== id));
  };

  const handleDeleteSource = async (sourceId) => {
    await deleteSource(sourceId);
    setSources((prev) => prev.filter((s) => s.source_id !== sourceId));
  };

  const sqlSources = sources.filter((s) => s.source_type === 'sql');
  const tabularSources = sources.filter((s) => s.source_type === 'tabular');
  const apiSources = sources.filter((s) => s.source_type === 'rest_api');
  const mcpSources = sources.filter((s) => s.source_type === 'mcp');

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <header className="flex min-h-[56px] shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] bg-[#FFFFFF] px-6 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Spreadsheets &amp; Connected Data
          </h1>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
            <Lock className="h-3.5 w-3.5" />
            <span>Encrypted &amp; Read-Only</span>
          </span>
        </div>
        <div>
          <input
            ref={sheetRef}
            type="file"
            accept=".csv,.xlsx,.xls"
            className="hidden"
            onChange={handleSpreadsheetUpload}
          />
          <button
            type="button"
            onClick={() => sheetRef.current?.click()}
            className="nx-btn-primary"
          >
            <FileSpreadsheet className="h-4 w-4" />
            <span>Upload Excel or CSV</span>
          </button>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {statusBanner && (
            <div className="flex items-center justify-between rounded-md border border-[#10B981]/40 bg-[#FFFFFF] px-4 py-2.5 text-[13px] text-[#059669]">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" />
                <span>{statusBanner}</span>
              </div>
              <button
                type="button"
                onClick={() => setStatusBanner(null)}
                className="font-mono text-[12px] text-[#64748B] hover:text-[#0F172A]"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* 2x2 Source Grid */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Card 1: Read-Only SQL Databases */}
            <section className="nx-card flex flex-col overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-[#2563EB]" />
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    Company Databases (Read-Only)
                  </h2>
                </div>
                <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                  {sqlSources.length} active
                </span>
              </div>
              <div className="divide-y divide-[#E2E8F0]">
                {sqlSources.map((src) => (
                  <div key={src.source_id} className="flex items-center justify-between px-4 py-3">
                    <div>
                      <div className="font-medium text-[#0F172A]">{src.name}</div>
                      <div className="font-mono text-[12px] text-[#64748B]">
                        {src.dialect} · Masked key: <span className="text-[#0F172A]">{src.credential_hint}</span>
                      </div>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#059669]">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>{src.tables_count} tables</span>
                    </span>
                  </div>
                ))}
              </div>
              <form
                onSubmit={handleConnectSql}
                autoComplete="off"
                className="mt-auto grid grid-cols-1 gap-2 border-t border-[#E2E8F0] bg-[#F8FAFC] p-4 sm:grid-cols-12"
              >
                <input
                  type="text"
                  name="db_connector_label"
                  autoComplete="off"
                  placeholder="Connector name (e.g. ERP Replica)"
                  value={sqlForm.name}
                  onChange={(e) => setSqlForm((f) => ({ ...f, name: e.target.value }))}
                  className="nx-input sm:col-span-5"
                />
                <input
                  type="password"
                  name="db_connection_uri"
                  autoComplete="new-password"
                  placeholder="postgresql://readonly:...@host/db"
                  value={sqlForm.connection_uri}
                  onChange={(e) => setSqlForm((f) => ({ ...f, connection_uri: e.target.value }))}
                  className="nx-input sm:col-span-4"
                />
                <button type="submit" className="nx-btn-secondary sm:col-span-3">
                  <Plus className="h-4 w-4" />
                  <span>Connect</span>
                </button>
              </form>
            </section>

            {/* Card 2: DuckDB Parquet Spreadsheets */}
            <section className="nx-card flex flex-col overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex items-center gap-2">
                  <FileSpreadsheet className="h-4 w-4 text-[#10B981]" />
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    DuckDB Parquet Spreadsheets
                  </h2>
                </div>
                <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                  {tabularSources.length} datasets
                </span>
              </div>
              <div className="divide-y divide-[#E2E8F0]">
                {tabularSources.map((src) => {
                  const totalRows =
                    (src.datasets || []).reduce((acc, d) => acc + (Number(d.row_count) || 0), 0) ||
                    src.row_count_estimate ||
                    0;
                  const tableNames = (src.datasets || []).map((d) => d.table_name).join(', ');
                  return (
                    <div key={src.source_id} className="flex items-center justify-between gap-3 px-4 py-3">
                      <div className="min-w-0">
                        <div className="truncate font-medium text-[#0F172A]">{src.name}</div>
                        <div className="truncate font-mono text-[12px] text-[#64748B]">
                          {tableNames || src.credential_hint || 'DuckDB Parquet'}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2.5">
                        <span className="font-mono text-[12px] text-[#0F172A] nx-tabular">
                          {totalRows.toLocaleString()} rows
                        </span>
                        <button
                          type="button"
                          onClick={() => handleDeleteSource(src.source_id)}
                          title="Remove dataset"
                          className="flex h-7 w-7 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#64748B] hover:border-[#DC2626]/40 hover:text-[#DC2626]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            {/* Card 3: Declared REST APIs */}
            <section className="nx-card overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex items-center gap-2">
                  <Webhook className="h-4 w-4 text-[#0EA5E9]" />
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    Declared REST APIs (Allowlisted GET)
                  </h2>
                </div>
                <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                  {apiSources.length} specs
                </span>
              </div>
              <div className="divide-y divide-[#E2E8F0]">
                {apiSources.map((src) => (
                  <div key={src.source_id} className="flex items-center justify-between px-4 py-3">
                    <div>
                      <div className="font-medium text-[#0F172A]">{src.name}</div>
                      <div className="font-mono text-[12px] text-[#64748B]">
                        {src.dialect} · {src.credential_hint}
                      </div>
                    </div>
                    <span className="rounded-full border border-[#E2E8F0] bg-[#F1F5F9] px-2.5 py-0.5 font-mono text-[12px] text-[#0F172A] nx-tabular">
                      {src.operations_count} ops
                    </span>
                  </div>
                ))}
              </div>
            </section>

            {/* Card 4: MCP Servers */}
            <section className="nx-card overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                <div className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-[#D97706]" />
                  <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                    MCP Tool Servers (HITL Gated)
                  </h2>
                </div>
                <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                  {mcpSources.length} gateways
                </span>
              </div>
              <div className="divide-y divide-[#E2E8F0]">
                {mcpSources.map((src) => (
                  <div key={src.source_id} className="flex items-center justify-between px-4 py-3">
                    <div>
                      <div className="font-medium text-[#0F172A]">{src.name}</div>
                      <div className="font-mono text-[12px] text-[#64748B]">
                        {src.dialect} · {src.credential_hint}
                      </div>
                    </div>
                    <span className="rounded-full bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] text-[#059669] nx-tabular">
                      {src.operations_count} tools
                    </span>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {/* Business Glossary (source_aliases) Manager */}
          <section className="nx-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] px-4 py-3">
              <div className="flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-[#2563EB]" />
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  Business Glossary (`source_aliases`)
                </h2>
              </div>
              <span className="font-mono text-[12px] text-[#64748B]">
                Injected deterministically into Text-to-SQL schema catalog
              </span>
            </div>

            <form
              onSubmit={handleAddAlias}
              className="grid grid-cols-1 gap-2.5 border-b border-[#E2E8F0] bg-[#F8FAFC] p-4 md:grid-cols-12"
            >
              <input
                type="text"
                placeholder="Term (e.g. Net ARR)"
                value={aliasForm.alias}
                onChange={(e) => setAliasForm((f) => ({ ...f, alias: e.target.value }))}
                className="nx-input md:col-span-2"
              />
              <input
                type="text"
                placeholder="Table (e.g. revenue_ledger)"
                value={aliasForm.table_or_operation}
                onChange={(e) =>
                  setAliasForm((f) => ({ ...f, table_or_operation: e.target.value }))
                }
                className="nx-input md:col-span-3"
              />
              <input
                type="text"
                placeholder="SQL Expression (e.g. gross_arr - churn_discount)"
                value={aliasForm.expression}
                onChange={(e) => setAliasForm((f) => ({ ...f, expression: e.target.value }))}
                className="nx-input font-mono text-[13px] md:col-span-5"
              />
              <button type="submit" className="nx-btn-primary md:col-span-2">
                <Plus className="h-4 w-4" />
                <span>Add Term</span>
              </button>
            </form>

            <div className="divide-y divide-[#E2E8F0]">
              {aliases.map((al) => (
                <div
                  key={al.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-[#0F172A]">{al.alias}</span>
                      <span className="font-mono text-[12px] text-[#64748B]">
                        ({al.table_or_operation})
                      </span>
                    </div>
                    <div className="mt-1 font-mono text-[13px] text-[#2563EB]">{al.expression}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRemoveAlias(al.id)}
                    className="flex h-8 w-8 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#64748B] hover:border-[#DC2626]/40 hover:text-[#DC2626]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
