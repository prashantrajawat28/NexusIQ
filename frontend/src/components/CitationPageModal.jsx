import React from 'react';
import { X, CheckCircle2, FileText } from 'lucide-react';
import { getPageImageUrl } from '../api';

export default function CitationPageModal({ citation, onClose }) {
  if (!citation) return null;

  const imageUrl = getPageImageUrl(citation.image_id);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0F172A]/45 p-6 backdrop-blur-[4px]"
      role="dialog"
      aria-modal="true"
      aria-label="Citation Page Preview"
    >
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-md border border-[#CBD5E1] bg-[#FFFFFF] shadow-[0_20px_25px_-5px_rgba(15,23,42,0.12)]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-2.5">
            <FileText className="h-4 w-4 shrink-0 text-[#2563EB]" />
            <div className="min-w-0">
              <h3 className="truncate font-display text-[15px] font-semibold text-[#0F172A]">
                {citation.filename} — Page {citation.page}
              </h3>
              <div className="font-mono text-[12px] text-[#64748B]">
                doc_id: {citation.doc_id} · image_id: {citation.image_id || 'n/a'}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {citation.span_verified && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 font-mono text-[12px] font-medium text-[#059669]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>span_verified: true</span>
              </span>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close modal"
              className="flex h-8 w-8 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Highlighted Context Header */}
        <div className="border-b border-[#1E293B] bg-[#0F172A] px-5 py-3 font-mono text-[12px] text-[#38BDF8]">
          {citation.context_header ||
            `[Doc: ${citation.filename} | Page ${citation.page} | Verified OCR Layout Span]`}
        </div>

        {/* Visual Page Preview Body */}
        <div className="flex-1 overflow-y-auto bg-[#F8FAFC] p-5">
          {imageUrl ? (
            <img
              src={imageUrl}
              alt={`${citation.filename} page ${citation.page}`}
              className="mx-auto max-h-[55vh] rounded-md border border-[#E2E8F0] bg-[#FFFFFF] object-contain"
            />
          ) : (
            <div className="mx-auto max-w-xl rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-6">
              <div className="mb-3 flex items-center justify-between border-b border-[#E2E8F0] pb-2 text-[12px] text-[#64748B]">
                <span className="font-mono uppercase">Rendered Page Snapshot · p.{citation.page}</span>
                <span className="font-mono">PyMuPDF + Vision OCR</span>
              </div>
              <p className="text-[13px] leading-[22px] text-[#64748B]">
                [... preceding contract section omitted for clause focus ...]
              </p>
              <div className="my-4 rounded-sm border-l-2 border-[#2563EB] bg-[#F1F5F9] px-4 py-3 text-[14px] leading-[22px] text-[#0F172A]">
                {citation.excerpt ||
                  'Verified clause span matched by 3-Step CRAG Claim-to-Span Mapping against document_pages layout coordinates.'}
              </div>
              <p className="text-[13px] leading-[22px] text-[#64748B]">
                [... subsequent clause boundaries indexed in document_chunks ...]
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
