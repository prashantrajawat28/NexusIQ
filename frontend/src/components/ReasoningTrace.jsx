import React, { useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, Loader2, Terminal } from 'lucide-react';

export default function ReasoningTrace({
  steps = [],
  isStreaming = false,
  liveStage = null,
  telemetry = null,
}) {
  const [expanded, setExpanded] = useState(false);

  if (steps.length === 0 && !isStreaming) return null;

  const totalMs = steps.reduce((acc, s) => acc + (Number(s.duration_ms) || 0), 0);

  return (
    <div className="mt-3 overflow-hidden rounded-md border border-[#1E293B] bg-[#0F172A] text-[#F8FAFC]">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between px-3.5 py-2.5 text-left transition-colors hover:bg-[#1E293B]/60"
      >
        <div className="flex items-center gap-2">
          {expanded ? (
            <ChevronDown className="h-4 w-4 text-[#94A3B8]" />
          ) : (
            <ChevronRight className="h-4 w-4 text-[#94A3B8]" />
          )}
          <Terminal className="h-3.5 w-3.5 text-[#38BDF8]" />
          <span className="text-[12px] font-medium text-[#F8FAFC]">
            {expanded ? 'Hide how AI found this' : 'Show how AI found this'}
          </span>
          <span className="rounded-full bg-[#1E293B] px-2 py-0.5 font-mono text-[12px] text-[#94A3B8] nx-tabular">
            {steps.length} {steps.length === 1 ? 'step' : 'steps'}
          </span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[12px] text-[#94A3B8] nx-tabular">
          {isStreaming ? (
            <span className="inline-flex items-center gap-1.5 text-[#38BDF8]">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>{liveStage?.detail || 'Executing...'}</span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-[#34D399]">
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>{Math.round(totalMs)} ms</span>
            </span>
          )}
        </div>
      </button>

      {expanded && (
        <div className="divide-y divide-[#1E293B] border-t border-[#1E293B]">
          {telemetry && (telemetry.llmModel || telemetry.ragUsed) && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 bg-[#1E293B]/45 px-3.5 py-2 font-mono text-[12px]">
              <span className="text-[#94A3B8]">
                Engine:{' '}
                <strong className={telemetry.usedLiveLlm ? 'text-[#34D399]' : 'text-[#FBBF24]'}>
                  {telemetry.usedLiveLlm
                    ? `${telemetry.llmProvider} (${telemetry.llmModel}${
                        telemetry.llmApiSurface ? ` · ${telemetry.llmApiSurface}` : ''
                      })`
                    : 'Offline Fallback'}
                </strong>
              </span>
              <span className="text-[#94A3B8]">
                RAG:{' '}
                <strong className="text-[#38BDF8]">
                  {telemetry.ragUsed
                    ? `Yes (${telemetry.ragChunkCount || 0} chunks)`
                    : 'No'}
                </strong>
              </span>
              {telemetry.tokenUsage && telemetry.tokenUsage.total_tokens > 0 && (
                <span className="text-[#94A3B8]">
                  Tokens:{' '}
                  <strong className="text-[#E2E8F0]">
                    {telemetry.tokenUsage.input_tokens || 0} in / {telemetry.tokenUsage.output_tokens || 0} out
                  </strong>
                </span>
              )}
              {telemetry.decisionVerdict && telemetry.decisionVerdict.grounded_prob != null && (
                <span className="text-[#94A3B8]">
                  Decisions API:{' '}
                  <strong className="text-[#34D399]">
                    {telemetry.decisionVerdict.model} ·{' '}
                    {Math.round(telemetry.decisionVerdict.grounded_prob * 100)}%
                  </strong>
                </span>
              )}
              {telemetry.fallbackReason && !telemetry.usedLiveLlm && (
                <span className="text-[#FBBF24]">Reason: {telemetry.fallbackReason}</span>
              )}
            </div>
          )}
          {steps.map((step, idx) => (
            <div
              key={`${step.node}-${idx}`}
              className="flex items-start justify-between gap-3 px-3.5 py-2.5 font-mono text-[12px]"
            >
              <div className="flex min-w-0 items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#34D399]" />
                <div className="min-w-0">
                  <span className="font-semibold text-[#38BDF8]">{step.node}</span>
                  <span className="mx-2 text-[#475569]">/</span>
                  <span className="text-[#E2E8F0]">{step.summary}</span>
                </div>
              </div>
              <span className="shrink-0 text-[#94A3B8] nx-tabular">
                {Math.round(Number(step.duration_ms) || 0)} ms
              </span>
            </div>
          ))}
          {isStreaming && liveStage && (
            <div className="flex items-center justify-between gap-3 px-3.5 py-2.5 font-mono text-[12px]">
              <div className="flex items-center gap-2.5 text-[#38BDF8]">
                <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
                <span>{liveStage.stage}</span>
                <span className="text-[#94A3B8]">— {liveStage.detail}</span>
              </div>
              <span className="text-[#94A3B8]">live</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
