import React, { useEffect, useRef, useState } from 'react';
import {
  Send,
  Paperclip,
  Brain,
  Trash2,
  X,
  CheckCircle2,
  Loader2,
  FileText,
  Globe,
  Mic,
  MicOff,
  Sparkles,
  AlertTriangle,
  Copy,
  Check,
  ArrowUpRight,
} from 'lucide-react';
import {
  streamChat,
  listMemories,
  deleteMemory,
  approveHitlAction,
  uploadDocument,
  isDemoMode,
} from '../api';
import ReasoningTrace from '../components/ReasoningTrace';
import SqlInspectorTable from '../components/SqlInspectorTable';
import AbstentionCallout from '../components/AbstentionCallout';
import ApprovalCard from '../components/ApprovalCard';
import CitationPageModal from '../components/CitationPageModal';

const DEMO_PROMPTS = [
  'Find the late-delivery fee in our vendor contract and calculate Q3 penalties',
  'Draft a bug ticket for the Q3 billing discrepancy',
  'What is our 2029 Mars revenue forecast? (Test "Not Found" safety)',
];

const LIVE_PROMPTS = [
  'Summarize the key rules in my uploaded document',
  'What are the main limits, caps, or deadlines mentioned?',
  'How many sick leaves can I take without a medical certificate?',
];

function renderInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={idx} className="font-semibold text-[#0F172A]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={idx}
          className="rounded bg-[#F1F5F9] px-1.5 py-0.5 font-mono text-[13px] text-[#0F172A]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function renderSimpleMarkdown(text) {
  if (!text) return null;
  const blocks = text.split(/\n\n+/);
  return blocks.map((block, bIdx) => {
    const lines = block
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean);

    // Pipe Markdown table rendering (| Header 1 | Header 2 |)
    if (
      lines.length >= 2 &&
      lines[0].includes('|') &&
      /^\|?[\s:-]+\|[\s|:-]+$/.test(lines[1])
    ) {
      const parseRow = (rowStr) =>
        rowStr
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((cell) => cell.trim());
      const headers = parseRow(lines[0]);
      const bodyRows = lines.slice(2).map(parseRow);
      return (
        <div key={bIdx} className="mb-3 overflow-x-auto rounded-md border border-[#E2E8F0] last:mb-0">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead>
              <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[12px] font-semibold text-[#475569]">
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="px-3 py-2">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0] bg-[#FFFFFF]">
              {bodyRows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-[#F8FAFC]">
                  {headers.map((_, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 text-[#0F172A]">
                      {renderInline(row[cIdx] || '')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    const isList = lines.length > 0 && lines.every((l) => /^[-•*]\s+/.test(l));
    if (isList) {
      return (
        <ul key={bIdx} className="mb-3 list-disc space-y-1.5 pl-5 text-[15px] leading-[24px] text-[#0F172A] last:mb-0">
          {lines.map((line, lIdx) => (
            <li key={lIdx}>{renderInline(line.replace(/^[-•*]\s+/, ''))}</li>
          ))}
        </ul>
      );
    }
    return (
      <p key={bIdx} className="mb-2.5 text-[15px] leading-[24px] text-[#0F172A] last:mb-0">
        {lines.map((line, lIdx) => (
          <React.Fragment key={lIdx}>
            {lIdx > 0 && <br />}
            {renderInline(line)}
          </React.Fragment>
        ))}
      </p>
    );
  });
}

export default function ChatWorkspace({ user, onNavigate }) {
  const [messages, setMessages] = useState([
    {
      id: 'welcome_1',
      role: 'assistant',
      content:
        'Hi! Ask anything about your uploaded PDFs, contracts, or spreadsheets. I will verify every answer against your files, cite exact page numbers, and create charts automatically.',
      routeLabel: 'Ready',
      cragScore: 1.0,
      reasoningSteps: [],
      citations: [],
    },
  ]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memories, setMemories] = useState([]);
  const [activeCitation, setActiveCitation] = useState(null);
  const [attachStatus, setAttachStatus] = useState(null);
  const [copiedMsgId, setCopiedMsgId] = useState(null);
  const [listening, setListening] = useState(false);
  const bottomRef = useRef(null);
  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);

  useEffect(() => {
    listMemories().then((res) => setMemories(res.items || []));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleDeleteMemory = async (id) => {
    await deleteMemory(id);
    setMemories((prev) => prev.filter((m) => m.id !== id));
  };

  const handleCopyAnswer = (msgId, content) => {
    if (!content) return;
    navigator.clipboard?.writeText(content);
    setCopiedMsgId(msgId);
    setTimeout(() => setCopiedMsgId(null), 1600);
  };

  const handleToggleVoice = () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setAttachStatus('Voice input requires Chrome or Edge browser.');
      setTimeout(() => setAttachStatus(null), 3000);
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'en-US';
    rec.interimResults = true;
    rec.onstart = () => {
      setListening(true);
      setAttachStatus('Listening... speak your question now.');
    };
    rec.onresult = (event) => {
      const transcript = Array.from(event.results)
        .map((r) => r[0].transcript)
        .join('');
      setInput(transcript);
    };
    rec.onerror = () => {
      setListening(false);
      setAttachStatus('Microphone access denied or unavailable.');
      setTimeout(() => setAttachStatus(null), 3000);
    };
    rec.onend = () => {
      setListening(false);
      setAttachStatus(null);
    };
    recognitionRef.current = rec;
    rec.start();
  };

  const handleQuickAttach = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAttachStatus(`Queuing ${file.name}...`);
    try {
      await uploadDocument(file, false);
      setAttachStatus(`Queued ${file.name} for contextual indexing`);
      setTimeout(() => setAttachStatus(null), 3000);
    } catch (err) {
      setAttachStatus(`Upload error: ${err.message}`);
    } finally {
      e.target.value = '';
    }
  };

  const handleSend = async (promptOverride = null) => {
    const query = (promptOverride ?? input).trim();
    if (!query || streaming) return;

    const userMsgId = `u_${Date.now()}`;
    const assistantMsgId = `a_${Date.now() + 1}`;
    setInput('');
    setStreaming(true);

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: 'user', content: query },
      {
        id: assistantMsgId,
        role: 'assistant',
        content: '',
        isStreaming: true,
        liveStage: { stage: 'routing', detail: 'Initializing LangGraph Supervisor...' },
        reasoningSteps: [],
        sql: null,
        rows: [],
        chartSpec: null,
        citations: [],
        approvalRequest: null,
        abstained: false,
        abstentionReason: null,
        routeLabel: null,
        cragScore: null,
        ttftMs: null,
        llmProvider: null,
        llmModel: null,
        llmApiSurface: null,
        tokenUsage: null,
        decisionVerdict: null,
        usedLiveLlm: null,
        ragUsed: false,
        ragChunkCount: 0,
        fallbackReason: null,
        followUps: [],
      },
    ]);

    const updateAssistant = (updater) => {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? updater(m) : m))
      );
    };

    try {
      await streamChat({
        question: query,
        sessionId,
        onEvent: (eventName, payload) => {
          if (eventName === 'stage') {
            updateAssistant((m) => ({ ...m, liveStage: payload }));
          } else if (eventName === 'reasoning') {
            updateAssistant((m) => ({
              ...m,
              reasoningSteps: [...m.reasoningSteps, payload],
            }));
          } else if (eventName === 'token') {
            updateAssistant((m) => ({
              ...m,
              content: m.content + (payload.text || ''),
            }));
          } else if (eventName === 'sql') {
            updateAssistant((m) => ({
              ...m,
              sql: payload.query || payload.sql,
              rows: payload.rows || [],
            }));
          } else if (eventName === 'chart_spec') {
            updateAssistant((m) => ({ ...m, chartSpec: payload }));
          } else if (eventName === 'citations') {
            updateAssistant((m) => ({
              ...m,
              citations: payload.items || [],
            }));
          } else if (eventName === 'approval_request') {
            updateAssistant((m) => ({
              ...m,
              approvalRequest: payload,
            }));
          } else if (eventName === 'done') {
            if (payload.session_id) setSessionId(payload.session_id);
            const agents = payload.agents_used || [];
            let routeLabel = 'CONVERSATION';
            if (agents.includes('documents') && agents.includes('database')) {
              routeLabel =
                payload.both_mode === 'sequential'
                  ? 'BOTH · MULTI-HOP'
                  : 'BOTH · PARALLEL';
            } else if (agents.includes('documents')) {
              routeLabel = 'DOCUMENTS';
            } else if (agents.includes('database')) {
              routeLabel = 'DATABASE';
            } else if (agents.includes('api')) {
              routeLabel = 'API / MCP';
            }

            updateAssistant((m) => ({
              ...m,
              isStreaming: false,
              liveStage: null,
              routeLabel,
              cragScore: payload.crag_score ?? null,
              abstained: Boolean(payload.abstained),
              abstentionReason: payload.abstention_reason || null,
              ttftMs: payload.ttft_ms || 410,
              llmProvider: payload.llm_provider || null,
              llmModel: payload.llm_model || null,
              llmApiSurface: payload.llm_api_surface || null,
              tokenUsage: payload.token_usage || null,
              decisionVerdict: payload.decision_verdict || null,
              usedLiveLlm:
                typeof payload.used_live_llm === 'boolean' ? payload.used_live_llm : null,
              ragUsed: Boolean(payload.rag_used),
              ragChunkCount: Number(payload.rag_chunk_count || 0),
              fallbackReason: payload.fallback_reason || null,
              followUps: Array.isArray(payload.follow_ups) ? payload.follow_ups : [],
            }));
          }
        },
      });
    } catch (err) {
      updateAssistant((m) => ({
        ...m,
        isStreaming: false,
        liveStage: null,
        content:
          m.content ||
          `Stream interrupted: ${err.message}. Check backend availability or switch to Demo Mode.`,
      }));
    } finally {
      setStreaming(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Top Status Header (56px) */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#E2E8F0] bg-[#FFFFFF] px-6">
        <div className="flex items-center gap-3">
          <h1 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-[#0F172A]">
            Ask AI
          </h1>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 text-[12px] font-medium text-[#059669]">
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>Fact-Check Active</span>
          </span>
          <span className="hidden items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-0.5 text-[12px] text-[#475569] sm:inline-flex">
            <Globe className="h-3.5 w-3.5 text-[#64748B]" />
            <span>Auto-Language</span>
          </span>
        </div>

        <button
          type="button"
          onClick={() => setMemoryOpen((v) => !v)}
          className="nx-btn-secondary"
        >
          <Brain className="h-4 w-4 text-[#2563EB]" />
          <span>Saved Preferences</span>
          <span className="rounded-full bg-[#F1F5F9] px-2 py-0.5 font-mono text-[12px] text-[#0F172A] nx-tabular">
            {memories.length}
          </span>
        </button>
      </header>

      {/* Main Split Area (Messages + Optional Personal Memory Drawer) */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          {/* Message Stream */}
          <div className="flex-1 overflow-y-auto px-6 py-6">
            <div className="mx-auto max-w-4xl space-y-5">
              {messages.map((msg) => {
                if (msg.role === 'user') {
                  return (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-2xl rounded-md border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-3 text-[15px] leading-[24px] text-[#0F172A] shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
                        {msg.content}
                      </div>
                    </div>
                  );
                }

                return (
                  <article
                    key={msg.id}
                    className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
                  >
                    {/* Route & Verification Strip */}
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[12px] font-semibold text-[#0F172A]">
                          NexusIQ
                        </span>
                        {msg.routeLabel && msg.routeLabel !== 'Ready' && (
                          <span className="rounded-full border border-[#E2E8F0] bg-[#F1F5F9] px-2.5 py-0.5 text-[12px] font-medium text-[#0F172A]">
                            {msg.routeLabel.includes('BOTH')
                              ? `RAG + SQL${msg.ragChunkCount ? ` · ${msg.ragChunkCount} chunks` : ''}`
                              : msg.routeLabel.includes('DOC')
                              ? `RAG · ${msg.ragChunkCount || msg.citations?.length || 0} chunks`
                              : msg.routeLabel.includes('DATA')
                              ? 'Checked Spreadsheets'
                              : 'Direct Reply'}
                          </span>
                        )}
                        {!msg.isStreaming && msg.usedLiveLlm === true && msg.llmModel && (
                          <span
                            title={`Answered live by ${msg.llmProvider} (${msg.llmModel})`}
                            className="inline-flex items-center gap-1 rounded-full border border-[#2563EB]/20 bg-[#2563EB]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#1D4ED8]"
                          >
                            <Sparkles className="h-3 w-3" />
                            <span>
                              {msg.llmProvider === 'gemini'
                                ? `Gemini · ${msg.llmModel}`
                                : `${msg.llmProvider} · ${msg.llmModel}`}
                            </span>
                          </span>
                        )}
                        {!msg.isStreaming && msg.usedLiveLlm === false && msg.routeLabel !== 'Ready' && (
                          <span
                            title={msg.fallbackReason || 'Answered using offline grounded fallback'}
                            className="inline-flex items-center gap-1 rounded-full border border-[#F59E0B]/30 bg-[#FEF3C7] px-2.5 py-0.5 text-[12px] font-medium text-[#92400E]"
                          >
                            <AlertTriangle className="h-3 w-3" />
                            <span>Offline Fallback</span>
                          </span>
                        )}
                        {msg.isStreaming && msg.liveStage && (
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#0EA5E9]/30 bg-[#0EA5E9]/10 px-2.5 py-0.5 text-[12px] text-[#0284C7]">
                            <Loader2 className="h-3 w-3 animate-spin" />
                            <span>{msg.liveStage.detail}</span>
                          </span>
                        )}
                        {!msg.isStreaming && msg.cragScore != null && !msg.abstained && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#10B981]/10 px-2.5 py-0.5 text-[12px] font-medium text-[#059669] nx-tabular">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            <span>Verified · {(msg.cragScore * 100).toFixed(0)}%</span>
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        {!msg.isStreaming && msg.content && !msg.abstained && (
                          <button
                            type="button"
                            onClick={() => handleCopyAnswer(msg.id, msg.content)}
                            title="Copy answer"
                            className="inline-flex items-center gap-1 rounded-sm border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-[12px] text-[#475569] transition-colors hover:bg-[#F1F5F9] hover:text-[#0F172A]"
                          >
                            {copiedMsgId === msg.id ? (
                              <>
                                <Check className="h-3 w-3 text-[#059669]" />
                                <span className="text-[#059669]">Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                <span>Copy</span>
                              </>
                            )}
                          </button>
                        )}
                        {msg.ttftMs && (
                          <span className="font-mono text-[12px] text-[#64748B] nx-tabular">
                            {(msg.ttftMs / 1000).toFixed(2)}s
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Fallback Notice Banner (if live API failed) */}
                    {!msg.isStreaming && msg.usedLiveLlm === false && msg.fallbackReason && !msg.abstained && (
                      <div className="mb-3 flex items-start gap-2 rounded-sm border border-[#F59E0B]/30 bg-[#FEF3C7]/60 px-3 py-2 text-[12px] text-[#92400E]">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>
                          <strong>Live AI unavailable:</strong> {msg.fallbackReason}. Showing matching excerpts directly from your document.
                        </span>
                      </div>
                    )}

                    {/* Prose or Unified Tabbed Answer/Chart/Table/Summary Card */}
                    {msg.abstained ? (
                      <AbstentionCallout reason={msg.abstentionReason} onNavigate={onNavigate} />
                    ) : msg.chartSpec || msg.sql || (msg.rows && msg.rows.length > 0) ? (
                      <SqlInspectorTable
                        sql={msg.sql}
                        rows={msg.rows}
                        chartSpec={msg.chartSpec}
                        summaryNode={renderSimpleMarkdown(msg.content)}
                      />
                    ) : (
                      <div>{renderSimpleMarkdown(msg.content)}</div>
                    )}

                    {/* Clause-Verified Inline Citation Chips */}
                    {Array.isArray(msg.citations) && msg.citations.length > 0 && !msg.abstained && (
                      <div className="mt-3 flex flex-wrap items-center gap-2">
                        {msg.citations.map((cit, idx) => {
                          if (cit.source_url) {
                            const importedLabel = cit.imported_at
                              ? new Date(cit.imported_at).toLocaleDateString(undefined, {
                                  month: 'short',
                                  day: 'numeric',
                                  year: 'numeric',
                                })
                              : null;
                            return (
                              <a
                                key={`${cit.doc_id}-${cit.page}-${idx}`}
                                href={cit.source_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                title={cit.source_url}
                                className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1 text-[12px] font-medium text-[#0F172A] transition-colors hover:border-[#2563EB] hover:bg-[#FFFFFF]"
                              >
                                <Globe className="h-3.5 w-3.5 text-[#2563EB]" />
                                <span>
                                  {cit.page_title || cit.filename}
                                  {importedLabel ? ` · Imported ${importedLabel}` : ''}
                                </span>
                                <ArrowUpRight className="h-3 w-3 text-[#64748B]" />
                                {cit.span_verified && (
                                  <CheckCircle2 className="h-3.5 w-3.5 text-[#059669]" />
                                )}
                              </a>
                            );
                          }
                          return (
                            <button
                              key={`${cit.doc_id}-${cit.page}-${idx}`}
                              type="button"
                              onClick={() => setActiveCitation(cit)}
                              className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1 text-[12px] font-medium text-[#0F172A] transition-colors hover:border-[#2563EB] hover:bg-[#FFFFFF]"
                            >
                              <FileText className="h-3.5 w-3.5 text-[#2563EB]" />
                              <span>
                                {cit.filename} · Page {cit.page}
                              </span>
                              {cit.span_verified && (
                                <CheckCircle2 className="h-3.5 w-3.5 text-[#059669]" />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}

                    {/* HITL Approval Card */}
                    {msg.approvalRequest && (
                      <ApprovalCard
                        request={msg.approvalRequest}
                        onResolve={approveHitlAction}
                      />
                    )}

                    {/* Dark Telemetry Reasoning Trace */}
                    <ReasoningTrace
                      steps={msg.reasoningSteps}
                      isStreaming={msg.isStreaming}
                      liveStage={msg.liveStage}
                      telemetry={{
                        llmProvider: msg.llmProvider,
                        llmModel: msg.llmModel,
                        llmApiSurface: msg.llmApiSurface,
                        tokenUsage: msg.tokenUsage,
                        decisionVerdict: msg.decisionVerdict,
                        usedLiveLlm: msg.usedLiveLlm,
                        ragUsed: msg.ragUsed,
                        ragChunkCount: msg.ragChunkCount,
                        fallbackReason: msg.fallbackReason,
                      }}
                    />

                    {/* Smart Follow-Up Chips */}
                    {!msg.isStreaming && Array.isArray(msg.followUps) && msg.followUps.length > 0 && (
                      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#E2E8F0] pt-3">
                        <span className="text-[12px] font-medium text-[#64748B]">Ask next:</span>
                        {msg.followUps.map((qText, fIdx) => (
                          <button
                            key={fIdx}
                            type="button"
                            disabled={streaming}
                            onClick={() => handleSend(qText)}
                            className="inline-flex items-center gap-1 rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1 text-[12px] text-[#475569] transition-colors hover:border-[#2563EB] hover:bg-[#FFFFFF] hover:text-[#1D4ED8]"
                          >
                            <span>{qText}</span>
                            <ArrowUpRight className="h-3 w-3" />
                          </button>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
              <div ref={bottomRef} />
            </div>
          </div>

          {/* Bottom Composer */}
          <div className="shrink-0 border-t border-[#E2E8F0] bg-[#FFFFFF] px-6 py-3.5">
            <div className="mx-auto max-w-4xl">
              {/* Quick Prompt Chips */}
              <div className="mb-2.5 flex flex-wrap items-center gap-2">
                {(isDemoMode() ? DEMO_PROMPTS : LIVE_PROMPTS).map((prompt, idx) => (
                  <button
                    key={idx}
                    type="button"
                    disabled={streaming}
                    onClick={() => handleSend(prompt)}
                    className="max-w-xs truncate rounded-full border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1 text-[12px] text-[#475569] transition-colors hover:border-[#CBD5E1] hover:bg-[#F1F5F9] hover:text-[#0F172A]"
                  >
                    {prompt}
                  </button>
                ))}
              </div>

              {attachStatus && (
                <div className="mb-2 font-mono text-[12px] text-[#059669]">{attachStatus}</div>
              )}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSend();
                }}
                className="flex items-center gap-2"
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  className="hidden"
                  onChange={handleQuickAttach}
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  title="Quick attach document"
                  className="nx-btn-secondary h-10 px-3"
                >
                  <Paperclip className="h-4 w-4 text-[#475569]" />
                  <span className="hidden sm:inline">File</span>
                </button>
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask a question about your documents or spreadsheets..."
                  className="nx-input h-10 flex-1"
                />
                <button
                  type="button"
                  aria-label={listening ? 'Stop voice input' : 'Speak your question'}
                  title={listening ? 'Stop voice input' : 'Speak your question'}
                  onClick={handleToggleVoice}
                  className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-sm border transition-colors ${
                    listening
                      ? 'border-[#DC2626] bg-[#FEE2E2] text-[#DC2626]'
                      : 'border-[#CBD5E1] bg-[#FFFFFF] text-[#475569] hover:bg-[#F1F5F9] hover:text-[#0F172A]'
                  }`}
                >
                  {listening ? (
                    <MicOff className="h-[18px] w-[18px] shrink-0 animate-pulse" />
                  ) : (
                    <Mic className="h-[18px] w-[18px] shrink-0" />
                  )}
                </button>
                <button
                  type="submit"
                  disabled={streaming || !input.trim()}
                  className="nx-btn-primary h-10 px-4"
                >
                  {streaming ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                  <span>Send</span>
                </button>
              </form>
            </div>
          </div>
        </div>

        {/* Personal Temporal Memory Drawer */}
        {memoryOpen && (
          <aside className="flex w-80 shrink-0 flex-col border-l border-[#E2E8F0] bg-[#FFFFFF]">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] px-4 py-3">
              <div>
                <h2 className="font-display text-[15px] font-semibold text-[#0F172A]">
                  Personal Episodic Memory
                </h2>
                <p className="font-mono text-[12px] text-[#64748B]">
                  scoped: ({user?.company_id}, uid:{user?.id})
                </p>
              </div>
              <button
                type="button"
                onClick={() => setMemoryOpen(false)}
                className="flex h-7 w-7 items-center justify-center rounded-sm border border-[#E2E8F0] text-[#475569] hover:bg-[#F1F5F9]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5 text-[12px] text-[#475569]">
              Active temporal facts (`valid_to IS NULL`). Pre-scrubbed by Presidio PII Vault.
            </div>

            <div className="flex-1 divide-y divide-[#E2E8F0] overflow-y-auto">
              {memories.map((mem) => (
                <div key={mem.id} className="p-4">
                  <div className="mb-1.5 flex items-center justify-between gap-2">
                    <span className="rounded-full border border-[#E2E8F0] bg-[#F1F5F9] px-2 py-0.5 font-mono text-[12px] text-[#475569]">
                      {mem.fact_type}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleDeleteMemory(mem.id)}
                      title="Revoke memory"
                      className="text-[#64748B] hover:text-[#DC2626]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <p className="text-[13px] leading-[19px] text-[#0F172A]">{mem.fact_text}</p>
                  <div className="mt-2 font-mono text-[12px] text-[#64748B] nx-tabular">
                    valid_from: {new Date(mem.valid_from).toLocaleDateString()}
                  </div>
                </div>
              ))}
              {memories.length === 0 && (
                <div className="p-6 text-center text-[13px] text-[#64748B]">
                  No active episodic memories stored.
                </div>
              )}
            </div>
          </aside>
        )}
      </div>

      {/* Visual Citation Page Preview Modal */}
      <CitationPageModal
        citation={activeCitation}
        onClose={() => setActiveCitation(null)}
      />
    </div>
  );
}
