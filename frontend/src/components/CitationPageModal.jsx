import React, { useEffect, useState } from 'react';
import { X, CheckCircle2, FileText, Loader2, AlertCircle, Highlighter } from 'lucide-react';
import { fetchPageImageBlobUrl } from '../api';

export default function CitationPageModal({ citation, onClose }) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [highlightMatches, setHighlightMatches] = useState(0);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState(null);

  const highlightText = citation?.highlight_text || citation?.excerpt || '';

  useEffect(() => {
    if (!citation?.image_id) {
      setBlobUrl(null);
      setHighlightMatches(0);
      setLoading(false);
      setLoadError(null);
      return undefined;
    }

    let active = true;
    let createdUrl = null;
    setLoading(true);
    setLoadError(null);
    setBlobUrl(null);
    setHighlightMatches(0);

    fetchPageImageBlobUrl(citation.image_id, highlightText)
      .then((res) => {
        if (!active) {
          if (res?.url) URL.revokeObjectURL(res.url);
          return;
        }
        createdUrl = res?.url || null;
        setBlobUrl(createdUrl);
        setHighlightMatches(res?.highlightMatches || 0);
      })
      .catch((err) => {
        if (active) setLoadError(err.message || 'Unable to load page image');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [citation?.image_id, highlightText]);

  if (!citation) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0F172A]/45 p-6 backdrop-blur-[4px]"
      role="dialog"
      aria-modal="true"
      aria-label="Citation Page Preview"
    >
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-md border border-[#CBD5E1] bg-[#FFFFFF] shadow-[0_20px_25px_-5px_rgba(15,23,42,0.12)]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-5 py-3.5">
          <div className="flex min-w-0 items-center gap-2.5">
            <FileText className="h-4 w-4 shrink-0 text-[#2563EB]" />
            <div className="min-w-0">
              <h3 className="truncate font-display text-[15px] font-semibold text-[#0F172A]">
                {citation.filename} — Page {citation.page}
              </h3>
              <div className="font-mono text-[12px] text-[#64748B]">
                Document preview · Page {citation.page}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {highlightMatches > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#F59E0B]/40 bg-[#FEF3C7] px-2.5 py-0.5 text-[12px] font-medium text-[#92400E]">
                <Highlighter className="h-3.5 w-3.5" />
                <span>Answer Highlighted</span>
              </span>
            )}
            {citation.span_verified && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Verified Source</span>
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

        {/* Matched Passage Strip */}
        {highlightText && (
          <div className="flex items-start gap-2.5 border-b border-[#F59E0B]/30 bg-[#FFFBEB] px-5 py-2.5 text-[13px] leading-[19px] text-[#78350F]">
            <Highlighter className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
            <div className="min-w-0">
              <span className="font-semibold text-[#92400E]">Matched passage: </span>
              <span>&ldquo;{highlightText}&rdquo;</span>
            </div>
          </div>
        )}

        {/* Visual Page Preview Body */}
        <div className="flex-1 overflow-y-auto bg-[#F8FAFC] p-5">
          {loading ? (
            <div className="flex h-64 items-center justify-center gap-2 text-[13px] text-[#64748B]">
              <Loader2 className="h-4 w-4 animate-spin text-[#2563EB]" />
              <span>Highlighting answer on PDF page...</span>
            </div>
          ) : blobUrl ? (
            <img
              src={blobUrl}
              alt={`${citation.filename} page ${citation.page} with highlighted answer`}
              className="mx-auto max-h-[62vh] rounded-md border border-[#E2E8F0] bg-[#FFFFFF] object-contain shadow-sm"
            />
          ) : (
            <div className="mx-auto max-w-xl rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-6">
              {loadError && (
                <div className="mb-3 flex items-center gap-2 rounded-sm border border-[#F59E0B]/30 bg-[#FEF3C7]/40 px-3 py-2 text-[12px] text-[#92400E]">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{loadError}</span>
                </div>
              )}
              <div className="mb-3 flex items-center justify-between border-b border-[#E2E8F0] pb-2 text-[12px] text-[#64748B]">
                <span className="font-mono uppercase">Page {citation.page} Excerpt</span>
                <span className="font-mono">Verified Reference</span>
              </div>
              <div className="my-3 rounded-sm border-l-2 border-[#2563EB] bg-[#F1F5F9] px-4 py-3 text-[14px] leading-[22px] text-[#0F172A]">
                {highlightText || 'Verified passage matched from this document page.'}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
