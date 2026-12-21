import React, { useState } from 'react';
import { ShieldAlert, CheckCircle2, XCircle, Pencil, Loader2 } from 'lucide-react';

export default function ApprovalCard({ request, onResolve }) {
  const [editing, setEditing] = useState(false);
  const [paramsText, setParamsText] = useState(JSON.stringify(request?.params || {}, null, 2));
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(request?.resolvedStatus || 'pending');
  const [receipt, setReceipt] = useState(request?.receipt || null);
  const [error, setError] = useState(null);

  if (!request) return null;

  const handleDecision = async (decision) => {
    setError(null);
    let parsedParams = request.params;
    if (editing) {
      try {
        parsedParams = JSON.parse(paramsText);
      } catch {
        setError('Invalid JSON payload. Fix syntax before approving.');
        return;
      }
    }
    setBusy(true);
    try {
      const res = await onResolve(request.action_id, decision, parsedParams);
      setStatus(decision);
      setReceipt(res?.receipt || (decision === 'approved' ? 'Action executed.' : 'Action rejected.'));
      setEditing(false);
    } catch (err) {
      setError(err.message || 'Failed to resolve approval.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-4 overflow-hidden rounded-md border border-[#D97706] bg-[#FFFFFF]">
      <div className="flex items-center justify-between border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-[#D97706]" />
          <span className="font-display text-[14px] font-semibold text-[#0F172A]">
            Human-in-the-Loop Action Approval
          </span>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 font-mono text-[12px] font-medium ${
            status === 'approved'
              ? 'bg-[#10B981]/10 text-[#059669]'
              : status === 'rejected'
                ? 'bg-[#DC2626]/10 text-[#DC2626]'
                : 'bg-[#D97706]/10 text-[#D97706]'
          }`}
        >
          {status === 'pending' ? 'PENDING APPROVAL' : status.toUpperCase()}
        </span>
      </div>

      <div className="p-4">
        <div className="mb-2 flex items-center justify-between text-[13px]">
          <span className="text-[#475569]">
            MCP Tool:{' '}
            <code className="rounded bg-[#F1F5F9] px-1.5 py-0.5 font-mono text-[12px] font-semibold text-[#0F172A]">
              {request.tool}
            </code>
          </span>
          <span className="font-mono text-[12px] text-[#64748B]">{request.action_id}</span>
        </div>

        {editing ? (
          <textarea
            value={paramsText}
            onChange={(e) => setParamsText(e.target.value)}
            rows={6}
            className="w-full rounded-md border border-[#1E293B] bg-[#0F172A] p-3 font-mono text-[12px] text-[#F8FAFC] focus:outline-none focus:ring-2 focus:ring-[#2563EB]"
          />
        ) : (
          <pre className="overflow-x-auto rounded-md border border-[#1E293B] bg-[#0F172A] p-3 font-mono text-[12px] leading-[18px] text-[#F8FAFC]">
            <code>{paramsText}</code>
          </pre>
        )}

        {error && <p className="mt-2 text-[13px] text-[#DC2626]">{error}</p>}

        {receipt && (
          <div className="mt-3 flex items-center gap-2 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-[13px] text-[#0F172A]">
            {status === 'approved' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#059669]" />
            ) : (
              <XCircle className="h-4 w-4 shrink-0 text-[#DC2626]" />
            )}
            <span>{receipt}</span>
          </div>
        )}

        {status === 'pending' && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => handleDecision('approved')}
              className="nx-btn-primary"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
              <span>Approve &amp; Execute</span>
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setEditing((v) => !v)}
              className="nx-btn-secondary"
            >
              <Pencil className="h-3.5 w-3.5" />
              <span>{editing ? 'Preview JSON' : 'Edit Parameters'}</span>
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => handleDecision('rejected')}
              className="nx-btn-secondary text-[#DC2626] hover:border-[#DC2626]/40"
            >
              <XCircle className="h-3.5 w-3.5" />
              <span>Reject Action</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
