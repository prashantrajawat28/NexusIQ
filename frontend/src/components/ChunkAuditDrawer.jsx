import React, { useEffect, useState } from 'react';
import { X, Layers, FileText, Loader2 } from 'lucide-react';
import { getDocumentChunks } from '../api';

export default function ChunkAuditDrawer({ documentItem, onClose }) {
  const [chunks, setChunks] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedChunk, setSelectedChunk] = useState(null);

  useEffect(() => {
    if (!documentItem) return;
    let active = true;
    setLoading(true);
    getDocumentChunks(documentItem.doc_id)
      .then((res) => {
        if (!active) return;
        const list = Array.isArray(res) ? res : res.items || [];
        setChunks(list);
        setSelectedChunk(list[0] || null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [documentItem]);

  if (!documentItem) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#0F172A]/45 backdrop-blur-[4px]"
      role="dialog"
      aria-modal="true"
      aria-label="Admin Chunk Audit Drawer"
    >
      <div className="flex h-full w-full max-w-4xl flex-col border-l border-[#CBD5E1] bg-[#FFFFFF] shadow-[0_20px_25px_-5px_rgba(15,23,42,0.12)]">
        {/* Drawer Header */}
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <Layers className="h-4 w-4 text-[#2563EB]" />
            <div>
              <h3 className="font-display text-[16px] font-semibold text-[#0F172A]">
                Chunk Boundary &amp; Contextual Header Audit
              </h3>
              <div className="font-mono text-[12px] text-[#64748B]">
                {documentItem.filename} · GET /documents/{documentItem.doc_id}/chunks
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="flex h-8 w-8 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Split-Pane Body */}
        {loading ? (
          <div className="flex flex-1 items-center justify-center gap-2 text-[13px] text-[#64748B]">
            <Loader2 className="h-4 w-4 animate-spin text-[#2563EB]" />
            <span>Loading contextual chunks...</span>
          </div>
        ) : (
          <div className="grid flex-1 grid-cols-12 overflow-hidden">
            {/* Left Pane: Rendered Page Thumbnail */}
            <div className="col-span-5 flex flex-col border-r border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <div className="mb-2 flex items-center justify-between text-[12px] font-semibold uppercase tracking-[0.03em] text-[#64748B]">
                <span>Document Page Thumbnail</span>
                <span className="font-mono nx-tabular">
                  Page {selectedChunk?.page_number || 1}
                </span>
              </div>
              <div className="flex flex-1 flex-col justify-between rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-4">
                <div>
                  <div className="mb-3 flex items-center gap-2 border-b border-[#E2E8F0] pb-2">
                    <FileText className="h-4 w-4 text-[#475569]" />
                    <span className="truncate font-mono text-[12px] text-[#0F172A]">
                      {documentItem.filename}
                    </span>
                  </div>
                  <div className="space-y-2.5 text-[12px] text-[#64748B]">
                    <div className="h-2.5 w-3/4 rounded bg-[#F1F5F9]" />
                    <div className="h-2.5 w-full rounded bg-[#F1F5F9]" />
                    <div className="rounded-sm border-l-2 border-[#2563EB] bg-[#F1F5F9] p-3 font-sans text-[13px] leading-[19px] text-[#0F172A]">
                      {selectedChunk?.raw_text || 'Select a chunk to inspect its page anchor.'}
                    </div>
                    <div className="h-2.5 w-5/6 rounded bg-[#F1F5F9]" />
                    <div className="h-2.5 w-2/3 rounded bg-[#F1F5F9]" />
                  </div>
                </div>
                <div className="mt-4 flex items-center justify-between border-t border-[#E2E8F0] pt-2.5 font-mono text-[12px] text-[#64748B]">
                  <span>block_type: {selectedChunk?.block_type || 'paragraph'}</span>
                  <span className="nx-tabular">{selectedChunk?.token_count || 42} tokens</span>
                </div>
              </div>
            </div>

            {/* Right Pane: Contextual Chunks List */}
            <div className="col-span-7 overflow-y-auto divide-y divide-[#E2E8F0]">
              {chunks.map((chunk) => {
                const active = selectedChunk?.chunk_id === chunk.chunk_id;
                return (
                  <button
                    key={chunk.chunk_id}
                    type="button"
                    onClick={() => setSelectedChunk(chunk)}
                    className={`block w-full p-4 text-left transition-colors ${
                      active ? 'bg-[#F1F5F9]' : 'bg-[#FFFFFF] hover:bg-[#F8FAFC]'
                    }`}
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[12px] font-semibold text-[#0F172A]">
                          {chunk.chunk_id}
                        </span>
                        <span className="rounded-full border border-[#E2E8F0] bg-[#FFFFFF] px-2 py-0.5 font-mono text-[12px] text-[#475569]">
                          {chunk.block_type}
                        </span>
                      </div>
                      <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                        p.{chunk.page_number}
                      </span>
                    </div>
                    <div className="mb-2 rounded-sm bg-[#0F172A] px-2.5 py-1.5 font-mono text-[12px] text-[#38BDF8]">
                      {chunk.context_header}
                    </div>
                    <p className="text-[13px] leading-[19px] text-[#475569]">{chunk.raw_text}</p>
                  </button>
                );
              })}
              {chunks.length === 0 && (
                <div className="p-8 text-center text-[13px] text-[#64748B]">
                  No indexed chunks found for this document.
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
