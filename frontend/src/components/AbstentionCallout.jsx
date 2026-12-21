import React from 'react';
import { AlertTriangle, FileUp, Database } from 'lucide-react';

export default function AbstentionCallout({ reason, onNavigate }) {
  return (
    <div className="mt-3 rounded-md border border-[#D97706] bg-[#FFFFFF] p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-sm bg-[#D97706]/10 text-[#D97706]">
          <AlertTriangle className="h-4 w-4" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="font-display text-[15px] font-semibold text-[#0F172A]">
              Insufficient verified evidence in your connected sources
            </h4>
            <span className="rounded-full border border-[#D97706]/40 bg-[#D97706]/10 px-2.5 py-0.5 font-mono text-[12px] font-medium text-[#D97706]">
              3-Step CRAG Calibrated Abstention
            </span>
          </div>
          <p className="mt-1.5 text-[14px] leading-[22px] text-[#475569]">
            {reason ||
              'Evidence confidence remained below the verification threshold after document and SQL fallback. Unverified parametric claims were suppressed.'}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {onNavigate && (
              <>
                <button
                  type="button"
                  onClick={() => onNavigate('documents')}
                  className="nx-btn-secondary h-8 px-3 text-[12px]"
                >
                  <FileUp className="h-3.5 w-3.5" />
                  <span>Upload Supporting Document</span>
                </button>
                <button
                  type="button"
                  onClick={() => onNavigate('sources')}
                  className="nx-btn-secondary h-8 px-3 text-[12px]"
                >
                  <Database className="h-3.5 w-3.5" />
                  <span>Connect Data Source</span>
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
