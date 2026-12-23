import React, { useEffect, useRef, useState } from 'react';
import {
  Upload,
  Lock,
  Globe,
  Layers,
  Trash2,
  CheckCircle2,
  Loader2,
  FileText,
  RefreshCw,
  Link2,
  ExternalLink,
  AlertCircle,
} from 'lucide-react';
import {
  listDocuments,
  uploadDocument,
  importDocumentUrl,
  deleteDocument,
  reindexDocument,
} from '../api';
import ChunkAuditDrawer from '../components/ChunkAuditDrawer';

export default function DocumentLibrary() {
  const [documents, setDocuments] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [isPrivate, setIsPrivate] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [urlInput, setUrlInput] = useState('');
  const [importingUrl, setImportingUrl] = useState(false);
  const [importFeedback, setImportFeedback] = useState(null);
  const [importError, setImportError] = useState(null);
  const [reindexingId, setReindexingId] = useState(null);
  const [auditDoc, setAuditDoc] = useState(null);
  const fileRef = useRef(null);

  const loadData = async () => {
    const res = await listDocuments();
    setDocuments(res.items || []);
    setJobs(res.jobs || []);
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleFileChange = async (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    setUploading(true);
    try {
      for (const file of files) {
        await uploadDocument(file, isPrivate);
      }
      await loadData();
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleDelete = async (docId) => {
    await deleteDocument(docId);
    setDocuments((prev) => prev.filter((d) => d.doc_id !== docId));
  };

  const handleReindex = async (docId) => {
    setReindexingId(docId);
    try {
      await reindexDocument(docId);
      await loadData();
      setTimeout(() => {
        loadData();
      }, 3000);
    } finally {
      setReindexingId(null);
    }
  };

  const handleImportUrl = async (e) => {
    e.preventDefault();
    const trimmed = urlInput.trim();
    if (!trimmed) return;
    setImportingUrl(true);
    setImportError(null);
    setImportFeedback(null);
    try {
      const res = await importDocumentUrl(trimmed, isPrivate);
      setUrlInput('');
      setImportFeedback(
        res.replaced_existing
          ? `Updated "${res.filename}" — old chunks replaced and re-indexing queued.`
          : `Imported "${res.filename}" — indexing into Hybrid RAG.`
      );
      await loadData();
      setTimeout(() => {
        loadData();
      }, 3000);
    } catch (err) {
      setImportError(err.message || 'Could not import web page URL.');
    } finally {
      setImportingUrl(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Header */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#E2E8F0] bg-[#FFFFFF] px-6">
        <div className="flex items-center gap-3">
          <h1 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Hybrid Document Library &amp; Chunk Audit
          </h1>
          <span className="rounded-full border border-[#E2E8F0] bg-[#F1F5F9] px-2.5 py-0.5 font-mono text-[12px] text-[#475569] nx-tabular">
            {documents.length} documents
          </span>
        </div>

        {/* Upload Toolbar */}
        <div className="flex items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-[13px] text-[#0F172A]">
            <input
              type="checkbox"
              checked={isPrivate}
              onChange={(e) => setIsPrivate(e.target.checked)}
              className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]"
            />
            <span>Private (Only Me)</span>
          </label>
          <input
            ref={fileRef}
            type="file"
            multiple
            accept=".pdf,.docx,.txt,.md"
            className="hidden"
            onChange={handleFileChange}
          />
          <button
            type="button"
            disabled={uploading}
            onClick={() => fileRef.current?.click()}
            className="nx-btn-primary"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Upload className="h-4 w-4" />
            )}
            <span>Upload Documents</span>
          </button>
        </div>
      </header>

      {/* Scrollable Workspace Content */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-6">
          {/* Web Page URL Importer (SSRF-Hardened) */}
          <section className="nx-card p-4">
            <form onSubmit={handleImportUrl} className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <div className="flex items-center gap-2 text-[13px] font-semibold text-[#0F172A] sm:shrink-0">
                <Link2 className="h-4 w-4 text-[#2563EB]" />
                <span>Import Web Page</span>
              </div>
              <input
                type="url"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://example.com/help/faq (re-importing the same URL updates its chunks)"
                className="nx-input flex-1"
                disabled={importingUrl}
                required
              />
              <button
                type="submit"
                disabled={importingUrl || !urlInput.trim()}
                className="nx-btn-primary shrink-0"
              >
                {importingUrl ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Globe className="h-4 w-4" />
                )}
                <span>{importingUrl ? 'Importing...' : 'Import URL'}</span>
              </button>
            </form>
            {importFeedback && (
              <div className="mt-2.5 flex items-center gap-2 rounded-sm border border-[#10B981]/30 bg-[#10B981]/10 px-3 py-2 text-[12px] text-[#047857]">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                <span>{importFeedback}</span>
              </div>
            )}
            {importError && (
              <div className="mt-2.5 flex items-center gap-2 rounded-sm border border-[#DC2626]/30 bg-[#DC2626]/5 px-3 py-2 text-[12px] text-[#DC2626]">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                <span>{importError}</span>
              </div>
            )}
          </section>

          {/* Live Async Ingestion Queue */}
          <section className="nx-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
              <div className="flex items-center gap-2">
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  Async Ingestion Queue (SKIP LOCKED Workers)
                </h2>
              </div>
              <span className="font-mono text-[12px] text-[#64748B]">
                Contextual Header Enrichment + BM25 + bge-m3
              </span>
            </div>
            <div className="divide-y divide-[#E2E8F0]">
              {jobs.map((job) => {
                const isProcessing = job.status === 'processing';
                return (
                  <div key={job.job_id} className="px-4 py-3.5">
                    <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {isProcessing ? (
                          <Loader2 className="h-4 w-4 animate-spin text-[#0EA5E9]" />
                        ) : (
                          <CheckCircle2 className="h-4 w-4 text-[#059669]" />
                        )}
                        <span className="font-medium text-[#0F172A]">{job.filename}</span>
                        <span className="font-mono text-[12px] text-[#64748B]">
                          {job.worker_id}
                        </span>
                      </div>
                      <div className="flex items-center gap-3 font-mono text-[12px] text-[#475569] nx-tabular">
                        <span>Heartbeat: {job.heartbeat_at}</span>
                        <span className="font-semibold text-[#0F172A]">{job.progress_pct}%</span>
                      </div>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
                      <div
                        className={`h-full rounded-full ${
                          isProcessing ? 'bg-[#2563EB]' : 'bg-[#10B981]'
                        }`}
                        style={{ width: `${job.progress_pct}%` }}
                      />
                    </div>
                    <div className="mt-1.5 text-[12px] text-[#64748B]">{job.progress_note}</div>
                  </div>
                );
              })}
              {jobs.length === 0 && (
                <div className="p-4 text-[13px] text-[#64748B]">
                  No active background ingestion jobs.
                </div>
              )}
            </div>
          </section>

          {/* Document Registry Table (1px divide-y) */}
          <section className="nx-card overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] px-4 py-3">
              <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                Uploaded Documents
              </h2>
              <span className="text-[12px] text-[#64748B]">
                Private to your company workspace
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[14px]">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[12px] font-semibold uppercase tracking-[0.03em] text-[#475569]">
                    <th className="px-4 py-2.5">Filename</th>
                    <th className="px-4 py-2.5">Extraction Mode</th>
                    <th className="px-4 py-2.5">Pages / Chunks</th>
                    <th className="px-4 py-2.5">Visibility</th>
                    <th className="px-4 py-2.5 text-right">Controls</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {documents.map((doc) => (
                    <tr key={doc.doc_id} className="hover:bg-[#F8FAFC]">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2.5">
                          {doc.source_url ? (
                            <Globe className="h-4 w-4 shrink-0 text-[#2563EB]" />
                          ) : (
                            <FileText className="h-4 w-4 shrink-0 text-[#475569]" />
                          )}
                          <div>
                            <div className="font-medium text-[#0F172A]">{doc.filename}</div>
                            {doc.source_url ? (
                              <a
                                href={doc.source_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-1 font-mono text-[12px] text-[#2563EB] hover:underline"
                              >
                                <span className="max-w-[320px] truncate">{doc.source_url}</span>
                                <ExternalLink className="h-3 w-3 shrink-0" />
                              </a>
                            ) : (
                              <div className="font-mono text-[12px] text-[#64748B]">
                                {doc.doc_id} · {doc.uploaded_by}
                              </div>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <span className="inline-block whitespace-nowrap rounded-full border border-[#E2E8F0] bg-[#FFFFFF] px-2.5 py-0.5 font-mono text-[12px] text-[#475569]">
                          {doc.extraction_mode}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-[13px] text-[#0F172A] nx-tabular">
                        {doc.num_pages} pp / {doc.chunk_count} chunks
                      </td>
                      <td className="px-4 py-3">
                        {doc.is_private ? (
                          <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-[#D97706]/30 bg-[#D97706]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#D97706]">
                            <Lock className="h-3.5 w-3.5" />
                            <span>Private</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-[#E2E8F0] bg-[#F1F5F9] px-2.5 py-0.5 text-[12px] font-medium text-[#475569]">
                            <Globe className="h-3.5 w-3.5" />
                            <span>Company-Wide</span>
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleReindex(doc.doc_id)}
                            disabled={reindexingId === doc.doc_id}
                            title="Re-extract and clean document text"
                            className="nx-btn-secondary h-8 whitespace-nowrap px-2.5 text-[12px]"
                          >
                            <RefreshCw
                              className={`h-3.5 w-3.5 text-[#475569] ${
                                reindexingId === doc.doc_id ? 'animate-spin' : ''
                              }`}
                            />
                            <span>Reindex</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => setAuditDoc(doc)}
                            className="nx-btn-secondary h-8 whitespace-nowrap px-2.5 text-[12px]"
                          >
                            <Layers className="h-3.5 w-3.5 text-[#2563EB]" />
                            <span>View Sections</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDelete(doc.doc_id)}
                            title="Delete document"
                            className="flex h-8 w-8 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#64748B] hover:border-[#DC2626]/40 hover:text-[#DC2626]"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>

      {/* Admin Chunk Preview & Audit Drawer */}
      <ChunkAuditDrawer documentItem={auditDoc} onClose={() => setAuditDoc(null)} />
    </div>
  );
}
