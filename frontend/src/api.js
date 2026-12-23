/**
 * NexusIQ API Client & Interactive Demo Mode Provider
 *
 * - Supports Bearer JWT in memory + silent httpOnly /auth/refresh rotation on 401
 * - Parses Server-Sent Events (SSE) from POST /chat/stream
 *   (stage, reasoning, token, sql, chart_spec, citations, approval_request, done)
 * - Seamlessly falls back to Interactive Demo Mode when selected on the login screen
 */

const API_BASE = '/api';

let accessToken = typeof window !== 'undefined' ? window.__NEXUSIQ_ACCESS_TOKEN__ || null : null;
let demoMode = false;

export function setAccessToken(token) {
  accessToken = token;
  if (typeof window !== 'undefined') {
    window.__NEXUSIQ_ACCESS_TOKEN__ = token;
  }
}

export function getAccessToken() {
  return accessToken;
}

export function setDemoMode(enabled) {
  demoMode = Boolean(enabled);
}

export function isDemoMode() {
  return demoMode;
}

// ---------------------------------------------------------------------------
// Realistic Demo Mode Fixtures (Architectural Slate & Dark Telemetry Showcase)
// ---------------------------------------------------------------------------
const DEMO_STORE = {
  user: {
    id: 1,
    company_id: 'acme_corp',
    email: 'elena.vance@acme-enterprise.io',
    full_name: 'Elena Vance',
    role: 'super_admin',
    is_active: true,
    permissions: ['chat', 'documents', 'sources', 'widget', 'evaluations', 'governance'],
  },
  memories: [
    {
      id: 'mem_01',
      fact_type: 'business_definition',
      fact_text: 'Net ARR is defined as gross_arr minus churn_discount excluding trial cohorts.',
      valid_from: '2026-10-12T09:14:22Z',
      valid_to: null,
      source_session_id: 'sess_891a',
    },
    {
      id: 'mem_02',
      fact_type: 'reporting_preference',
      fact_text: 'Always report EMEA and APAC fiscal quarters in USD with 2 decimal precision.',
      valid_from: '2026-11-03T16:40:05Z',
      valid_to: null,
      source_session_id: 'sess_904c',
    },
    {
      id: 'mem_03',
      fact_type: 'compliance_rule',
      fact_text: 'Exclude sandbox tenant_id = "test_staging" from all ERP purchase_orders queries.',
      valid_from: '2026-11-19T11:22:18Z',
      valid_to: null,
      source_session_id: 'sess_942b',
    },
  ],
  documents: [
    {
      doc_id: 'doc_v91',
      filename: 'Q3_2026_Vendor_SLA_Master.pdf',
      extraction_mode: 'Layout + Gemini Vision',
      num_pages: 18,
      chunk_count: 64,
      is_private: false,
      status: 'indexed',
      uploaded_by: 'elena.vance@acme-enterprise.io',
      created_at: '2026-12-18T14:20:00Z',
    },
    {
      doc_id: 'doc_f42',
      filename: 'EMEA_Subsidiary_Invoices_Q3.pdf',
      extraction_mode: 'Layout + Gemini Vision',
      num_pages: 24,
      chunk_count: 92,
      is_private: false,
      status: 'indexed',
      uploaded_by: 'marcus.chen@acme-enterprise.io',
      created_at: '2026-12-19T09:05:11Z',
    },
    {
      doc_id: 'doc_p11',
      filename: 'Executive_Comp_Audit_Draft.docx',
      extraction_mode: 'Native DOCX',
      num_pages: 9,
      chunk_count: 28,
      is_private: true,
      status: 'indexed',
      uploaded_by: 'elena.vance@acme-enterprise.io',
      created_at: '2026-12-20T17:44:02Z',
    },
    {
      doc_id: 'doc_s07',
      filename: 'Scanned_Customs_Manifest_DE.pdf',
      extraction_mode: 'Tesseract Local OCR',
      num_pages: 12,
      chunk_count: 41,
      is_private: false,
      status: 'indexed',
      uploaded_by: 'sara.lindqvist@acme-enterprise.io',
      created_at: '2026-12-21T08:12:45Z',
    },
  ],
  ingestionJobs: [
    {
      job_id: 'job_7741',
      filename: 'APAC_Supplier_Addendum_2026.pdf',
      status: 'processing',
      progress_pct: 78,
      progress_note: 'Layout Block Extraction + Contextual Header Enrichment + BM25 Indexing (78%)',
      worker_id: 'worker-pod-02',
      heartbeat_at: '2s ago',
    },
    {
      job_id: 'job_7740',
      filename: 'SOC2_TypeII_Controls_Matrix.pdf',
      status: 'completed',
      progress_pct: 100,
      progress_note: 'Indexed 114 contextual chunks into ChromaDB + BM25',
      worker_id: 'worker-pod-01',
      heartbeat_at: '4m ago',
    },
  ],
  chunksByDoc: {
    doc_v91: [
      {
        chunk_id: 'chk_v91_014',
        page_number: 7,
        block_type: 'table',
        context_header: '[Doc: Q3_2026_Vendor_SLA_Master.pdf | Section: 4.2 Late-Delivery Remedies | Page 7]',
        raw_text:
          'Clause 4.2.1: Shipments arriving more than five (5) business days past the contracted ETA incur a late-delivery penalty of 2.0% of gross invoice value per delayed purchase order, capped at 10.0%.',
        token_count: 48,
      },
      {
        chunk_id: 'chk_v91_015',
        page_number: 7,
        block_type: 'paragraph',
        context_header: '[Doc: Q3_2026_Vendor_SLA_Master.pdf | Section: 4.2 Late-Delivery Remedies | Page 7]',
        raw_text:
          'Grace Period Exclusion: Force majeure declarations submitted within 24 hours of port disruption suspend penalty accrual until customs clearance resumes.',
        token_count: 34,
      },
      {
        chunk_id: 'chk_v91_029',
        page_number: 14,
        block_type: 'heading',
        context_header: '[Doc: Q3_2026_Vendor_SLA_Master.pdf | Section: 6.1 Quarterly Reconciliation | Page 14]',
        raw_text:
          'All EMEA and NA vendor invoices exceeding $25,000 must reconcile against ERP purchase_orders prior to Net-30 settlement.',
        token_count: 29,
      },
    ],
  },
  sources: [
    {
      source_id: 'src_pg_erp',
      name: 'Production ERP Read-Replica',
      source_type: 'sql',
      dialect: 'postgresql',
      credential_hint: 'pg••••••••9a',
      status: 'connected',
      tables_count: 14,
      row_count_estimate: 1842900,
      last_synced: '2026-12-21T10:30:00Z',
    },
    {
      source_id: 'src_duck_q3',
      name: 'Q3_Regional_Targets_2026.xlsx',
      source_type: 'tabular',
      dialect: 'duckdb_parquet',
      credential_hint: 'parquet://cleaned/q3_targets',
      status: 'ready',
      tables_count: 2,
      row_count_estimate: 14820,
      last_synced: '2026-12-20T19:15:00Z',
    },
    {
      source_id: 'src_api_oms',
      name: 'Order Management REST API',
      source_type: 'rest_api',
      dialect: 'openapi_v3',
      credential_hint: 'bearer••••••••4f',
      status: 'connected',
      operations_count: 6,
      last_synced: '2026-12-21T10:12:00Z',
    },
    {
      source_id: 'src_mcp_jira',
      name: 'Enterprise MCP Gateway (Jira / Slack / Drive)',
      source_type: 'mcp',
      dialect: 'mcp_stdio_sse',
      credential_hint: 'oauth••••••••c2',
      status: 'connected',
      operations_count: 11,
      last_synced: '2026-12-21T10:40:00Z',
    },
  ],
  aliases: [
    {
      id: 'al_1',
      source_id: 'src_pg_erp',
      alias: 'Net ARR',
      table_or_operation: 'revenue_ledger',
      expression: 'gross_arr - churn_discount',
      description: 'Canonical recurring revenue excluding trial cohorts',
    },
    {
      id: 'al_2',
      source_id: 'src_pg_erp',
      alias: 'Late PO',
      table_or_operation: 'purchase_orders',
      expression: 'delivered_at > expected_eta + INTERVAL 5 DAY',
      description: 'Orders exceeding Clause 4.2.1 five-day grace window',
    },
    {
      id: 'al_3',
      source_id: 'src_duck_q3',
      alias: 'Quota Attainment',
      table_or_operation: 'q3_regional_targets',
      expression: 'actual_bookings / target_bookings',
      description: 'Quarterly sales quota ratio across EMEA, NA, APAC',
    },
  ],
  companies: [
    {
      company_id: 'acme_corp',
      name: 'Acme Enterprise Systems',
      status: 'active',
      plan: 'Enterprise VPC',
      users_count: 48,
      websites: ['https://shop.acme-enterprise.io', 'https://docs.acme-enterprise.io'],
    },
    {
      company_id: 'nordic_fin',
      name: 'Nordic Treasury Group',
      status: 'active',
      plan: 'Enterprise Cloud',
      users_count: 23,
      websites: ['https://portal.nordictreasury.se'],
    },
  ],
  apiKeys: [
    {
      id: 'key_01',
      company_id: 'acme_corp',
      label: 'Production Storefront Widget',
      key_prefix: 'mtl_live_8f4a',
      key_hash: 'sha256:9c8b4e117d20a5e91f8b3c4d6e7f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f',
      rate_limit_per_minute: 120,
      status: 'active',
      created_at: '2026-11-10T08:00:00Z',
    },
    {
      id: 'key_02',
      company_id: 'acme_corp',
      label: 'Docs Portal Shadow Widget',
      key_prefix: 'mtl_live_2d9c',
      key_hash: 'sha256:4a1e7b90c3f28e110a5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a',
      rate_limit_per_minute: 60,
      status: 'active',
      created_at: '2026-12-01T12:30:00Z',
    },
  ],
  auditLogs: [
    {
      id: 'aud_1094',
      timestamp: '2026-12-21T10:42:18Z',
      actor_email: 'elena.vance@acme-enterprise.io',
      action: 'hitl.action.approved',
      resource: 'mcp:jira_create_issue (KEY-402)',
      ip: '10.24.18.42',
      status: 'verified',
    },
    {
      id: 'aud_1093',
      timestamp: '2026-12-21T10:29:04Z',
      actor_email: 'elena.vance@acme-enterprise.io',
      action: 'widget.config.update',
      resource: 'company:acme_corp (allow_memory_write=false)',
      ip: '10.24.18.42',
      status: 'verified',
    },
    {
      id: 'aud_1092',
      timestamp: '2026-12-21T09:58:51Z',
      actor_email: 'marcus.chen@acme-enterprise.io',
      action: 'source.connect',
      resource: 'sql:src_pg_erp (Fernet vault sealed)',
      ip: '10.24.19.11',
      status: 'verified',
    },
    {
      id: 'aud_1091',
      timestamp: '2026-12-21T09:15:33Z',
      actor_email: 'sara.lindqvist@acme-enterprise.io',
      action: 'memory.revoked',
      resource: 'user_memory:mem_00 (superseded)',
      ip: '10.24.20.08',
      status: 'verified',
    },
    {
      id: 'aud_1090',
      timestamp: '2026-12-21T08:47:10Z',
      actor_email: 'elena.vance@acme-enterprise.io',
      action: 'document.ingest.queued',
      resource: 'doc:APAC_Supplier_Addendum_2026.pdf',
      ip: '10.24.18.42',
      status: 'verified',
    },
  ],
};

// ---------------------------------------------------------------------------
// Core HTTP Request Helper with Silent Refresh on 401
// ---------------------------------------------------------------------------
let refreshPromise = null;

async function silentRefresh() {
  if (!refreshPromise) {
    refreshPromise = fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
    })
      .then(async (res) => {
        if (!res.ok) {
          accessToken = null;
          return null;
        }
        const data = await res.json();
        accessToken = data.access_token || null;
        return data;
      })
      .catch(() => {
        accessToken = null;
        return null;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export async function apiRequest(path, options = {}) {
  const { method = 'GET', body, headers = {}, retryOn401 = true, isFormData = false } = options;
  const reqHeaders = { ...headers };
  if (accessToken) {
    reqHeaders.Authorization = `Bearer ${accessToken}`;
  }
  if (body && !isFormData && !reqHeaders['Content-Type']) {
    reqHeaders['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: 'include',
    headers: reqHeaders,
    body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
  });

  if (res.status === 401 && retryOn401 && !path.startsWith('/auth/')) {
    const refreshed = await silentRefresh();
    if (refreshed && refreshed.access_token) {
      return apiRequest(path, { ...options, retryOn401: false });
    }
  }

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errJson = await res.json();
      detail = errJson.detail || errJson.message || detail;
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail);
  }

  if (res.status === 204) return null;
  return res.json();
}

// ---------------------------------------------------------------------------
// Auth API
// ---------------------------------------------------------------------------
export async function login(email, password) {
  const data = await apiRequest('/auth/login', {
    method: 'POST',
    body: { email, password },
    retryOn401: false,
  });
  setDemoMode(false);
  setAccessToken(data.access_token);
  return data;
}

export async function loginDemo(role = 'super_admin') {
  setDemoMode(true);
  setAccessToken('demo_jwt_token');
  const user = { ...DEMO_STORE.user, role };
  return { access_token: 'demo_jwt_token', user };
}

export async function tryRestoreSession() {
  if (demoMode) {
    return { access_token: 'demo_jwt_token', user: DEMO_STORE.user };
  }
  const data = await silentRefresh();
  return data;
}

export async function logout() {
  if (!demoMode && accessToken) {
    try {
      await apiRequest('/auth/logout', { method: 'POST', retryOn401: false });
    } catch {
      // best effort
    }
  }
  setDemoMode(false);
  setAccessToken(null);
}

// ---------------------------------------------------------------------------
// Documents & Chunk Audit API
// ---------------------------------------------------------------------------
export async function listDocuments() {
  if (demoMode) {
    return { items: DEMO_STORE.documents, jobs: DEMO_STORE.ingestionJobs };
  }
  try {
    const [docsRes, jobsRes] = await Promise.allSettled([
      apiRequest('/documents'),
      apiRequest('/documents/jobs'),
    ]);
    const items =
      docsRes.status === 'fulfilled'
        ? Array.isArray(docsRes.value)
          ? docsRes.value
          : docsRes.value.items || []
        : [];
    const jobs =
      jobsRes.status === 'fulfilled'
        ? Array.isArray(jobsRes.value)
          ? jobsRes.value
          : jobsRes.value.items || []
        : [];
    return { items, jobs };
  } catch {
    return { items: [], jobs: [] };
  }
}

export async function uploadDocument(file, isPrivate = false) {
  if (demoMode) {
    const newDoc = {
      doc_id: `doc_${Math.random().toString(36).slice(2, 6)}`,
      filename: file.name,
      extraction_mode: file.name.endsWith('.docx') ? 'Native DOCX' : 'Layout + Gemini Vision',
      num_pages: 10,
      chunk_count: 34,
      is_private: isPrivate,
      status: 'indexed',
      uploaded_by: DEMO_STORE.user.email,
      created_at: new Date().toISOString(),
    };
    DEMO_STORE.documents = [newDoc, ...DEMO_STORE.documents];
    return newDoc;
  }
  const form = new FormData();
  form.append('file', file);
  form.append('is_private', String(isPrivate));
  return apiRequest('/documents/upload', { method: 'POST', body: form, isFormData: true });
}

export async function deleteDocument(docId) {
  if (demoMode) {
    DEMO_STORE.documents = DEMO_STORE.documents.filter((d) => d.doc_id !== docId);
    return { deleted: true };
  }
  return apiRequest(`/documents/${docId}`, { method: 'DELETE' });
}

export async function reindexDocument(docId) {
  if (demoMode) {
    return { job_id: `job_demo_${Date.now()}`, status: 'queued' };
  }
  return apiRequest(`/documents/${docId}/reindex`, { method: 'POST' });
}

export async function importDocumentUrl(url, isPrivate = false) {
  if (demoMode) {
    return {
      doc_id: `doc_demo_url_${Date.now()}`,
      job_id: `job_demo_url_${Date.now()}`,
      filename: 'Imported_Web_Page.md',
      source_url: url,
      status: 'queued',
      is_private: isPrivate,
      replaced_existing: false,
    };
  }
  return apiRequest('/documents/import-url', {
    method: 'POST',
    body: { url, is_private: isPrivate },
  });
}

export async function getDocumentChunks(docId) {
  if (demoMode) {
    const chunks = DEMO_STORE.chunksByDoc[docId] || DEMO_STORE.chunksByDoc.doc_v91;
    return { doc_id: docId, items: chunks };
  }
  return apiRequest(`/documents/${docId}/chunks`);
}

export function getPageImageUrl(imageId) {
  if (!imageId || demoMode) return null;
  return `${API_BASE}/documents/page-image/${encodeURIComponent(imageId)}`;
}

export async function fetchPageImageBlobUrl(imageId, highlightText = '', retryOn401 = true) {
  if (!imageId || demoMode) return { url: null, highlightMatches: 0 };
  const reqHeaders = {};
  if (accessToken) {
    reqHeaders.Authorization = `Bearer ${accessToken}`;
  }
  const params = new URLSearchParams();
  if (highlightText && highlightText.trim()) {
    params.set('highlight', highlightText.trim().slice(0, 500));
  }
  const qs = params.toString() ? `?${params.toString()}` : '';
  const res = await fetch(`${API_BASE}/documents/page-image/${encodeURIComponent(imageId)}${qs}`, {
    method: 'GET',
    credentials: 'include',
    headers: reqHeaders,
  });
  if (res.status === 401 && retryOn401) {
    const refreshed = await silentRefresh();
    if (refreshed && refreshed.access_token) {
      return fetchPageImageBlobUrl(imageId, highlightText, false);
    }
  }
  if (!res.ok) {
    throw new Error(`Could not load page preview (HTTP ${res.status})`);
  }
  const highlightMatches = Number(res.headers.get('X-Highlight-Matches') || 0);
  const blob = await res.blob();
  return { url: URL.createObjectURL(blob), highlightMatches };
}

// ---------------------------------------------------------------------------
// Data Sources & Business Glossary API
// ---------------------------------------------------------------------------
export async function listSources() {
  if (demoMode) {
    return { sources: DEMO_STORE.sources, aliases: DEMO_STORE.aliases };
  }
  try {
    const res = await apiRequest('/sources');
    return {
      sources: Array.isArray(res) ? res : res.items || res.sources || [],
      aliases: res.aliases || [],
    };
  } catch {
    return { sources: [], aliases: [] };
  }
}

export async function connectSqlSource(payload) {
  if (demoMode) {
    const item = {
      source_id: `src_sql_${Date.now().toString(36)}`,
      name: payload.name,
      source_type: 'sql',
      dialect: payload.dialect || 'postgresql',
      credential_hint: `${(payload.dialect || 'pg').slice(0, 2)}••••••••${Math.random().toString(16).slice(2, 4)}`,
      status: 'connected',
      tables_count: 8,
      row_count_estimate: 120400,
      last_synced: new Date().toISOString(),
    };
    DEMO_STORE.sources = [item, ...DEMO_STORE.sources];
    return item;
  }
  return apiRequest('/sources/database', { method: 'POST', body: payload });
}

export async function uploadSpreadsheetSource(file) {
  if (demoMode) {
    const item = {
      source_id: `src_duck_${Date.now().toString(36)}`,
      name: file.name,
      source_type: 'tabular',
      dialect: 'duckdb_parquet',
      credential_hint: `parquet://cleaned/${file.name.replace(/\W+/g, '_').toLowerCase()}`,
      status: 'ready',
      tables_count: 1,
      row_count_estimate: 4280,
      last_synced: new Date().toISOString(),
    };
    DEMO_STORE.sources = [item, ...DEMO_STORE.sources];
    return item;
  }
  const form = new FormData();
  form.append('file', file);
  return apiRequest('/sources/spreadsheet', { method: 'POST', body: form, isFormData: true });
}

export async function createSourceAlias(payload) {
  if (demoMode) {
    const item = { id: `al_${Date.now().toString(36)}`, ...payload };
    DEMO_STORE.aliases = [item, ...DEMO_STORE.aliases];
    return item;
  }
  return apiRequest('/sources/aliases', { method: 'POST', body: payload });
}

export async function deleteSourceAlias(aliasId) {
  if (demoMode) {
    DEMO_STORE.aliases = DEMO_STORE.aliases.filter((a) => a.id !== aliasId);
    return { deleted: true };
  }
  return apiRequest(`/sources/aliases/${aliasId}`, { method: 'DELETE' });
}

export async function deleteSource(sourceId) {
  if (demoMode) {
    DEMO_STORE.sources = DEMO_STORE.sources.filter((s) => s.source_id !== sourceId);
    return { deleted: true };
  }
  return apiRequest(`/sources/${sourceId}`, { method: 'DELETE' });
}

// ---------------------------------------------------------------------------
// Personal Episodic Memories API (GET / DELETE /memories)
// ---------------------------------------------------------------------------
export async function listMemories() {
  if (demoMode) {
    return { items: DEMO_STORE.memories };
  }
  try {
    const res = await apiRequest('/memories');
    return { items: Array.isArray(res) ? res : res.items || [] };
  } catch {
    return { items: [] };
  }
}

export async function deleteMemory(memoryId) {
  if (demoMode) {
    DEMO_STORE.memories = DEMO_STORE.memories.filter((m) => m.id !== memoryId);
    return { deleted: true };
  }
  return apiRequest(`/memories/${memoryId}`, { method: 'DELETE' });
}

// ---------------------------------------------------------------------------
// Governance: Companies, API Keys, Audit Logs
// ---------------------------------------------------------------------------
export async function getGovernanceData() {
  if (demoMode) {
    return {
      companies: DEMO_STORE.companies,
      users: [DEMO_STORE.user],
      apiKeys: DEMO_STORE.apiKeys,
      auditLogs: DEMO_STORE.auditLogs,
    };
  }
  const [companiesRes, usersRes, keysRes, auditRes] = await Promise.allSettled([
    apiRequest('/companies'),
    apiRequest('/users'),
    apiRequest('/api-keys'),
    apiRequest('/audit'),
  ]);
  return {
    companies:
      companiesRes.status === 'fulfilled'
        ? Array.isArray(companiesRes.value)
          ? companiesRes.value
          : companiesRes.value.items || []
        : [],
    users:
      usersRes.status === 'fulfilled'
        ? Array.isArray(usersRes.value)
          ? usersRes.value
          : usersRes.value.items || []
        : [],
    apiKeys:
      keysRes.status === 'fulfilled'
        ? Array.isArray(keysRes.value)
          ? keysRes.value
          : keysRes.value.items || []
        : [],
    auditLogs:
      auditRes.status === 'fulfilled'
        ? Array.isArray(auditRes.value)
          ? auditRes.value
          : auditRes.value.items || []
        : [],
  };
}

export async function createTeamUser({ fullName, email, password, role }) {
  return apiRequest('/users', {
    method: 'POST',
    body: {
      full_name: fullName,
      email,
      password,
      role,
    },
  });
}

export async function updateTeamUser(userId, payload) {
  return apiRequest(`/users/${userId}`, {
    method: 'PATCH',
    body: payload,
  });
}

export async function deactivateTeamUser(userId) {
  return apiRequest(`/users/${userId}`, {
    method: 'DELETE',
  });
}

export async function changePassword(currentPassword, newPassword) {
  const data = await apiRequest('/auth/change-password', {
    method: 'POST',
    body: {
      current_password: currentPassword,
      new_password: newPassword,
    },
  });
  if (data?.access_token) {
    setAccessToken(data.access_token);
  }
  return data;
}

export async function createApiKey(label, rateLimit = 120) {
  if (demoMode) {
    const prefix = `nx_live_${Math.random().toString(16).slice(2, 8)}`;
    const newKey = {
      id: `key_${Date.now().toString(36)}`,
      company_id: 'acme_corp',
      label,
      key_prefix: prefix,
      raw_key: `${prefix}_demo_secret_token`,
      key_hash: `sha256:${Array.from({ length: 64 }, () => Math.floor(Math.random() * 16).toString(16)).join('')}`,
      rate_limit_per_minute: Number(rateLimit) || 120,
      is_active: true,
      status: 'active',
      created_at: new Date().toISOString(),
    };
    DEMO_STORE.apiKeys = [newKey, ...DEMO_STORE.apiKeys];
    return newKey;
  }
  return apiRequest('/api-keys', {
    method: 'POST',
    body: { label, rate_limit_per_minute: Number(rateLimit) || 120 },
  });
}

export async function revokeApiKey(keyId) {
  if (demoMode) {
    DEMO_STORE.apiKeys = DEMO_STORE.apiKeys.map((k) =>
      k.id === keyId ? { ...k, is_active: false, status: 'revoked' } : k
    );
    return { revoked: true };
  }
  return apiRequest(`/api-keys/${keyId}`, { method: 'DELETE' });
}

export async function getEvaluationSummary() {
  if (demoMode) {
    return null;
  }
  return apiRequest('/evaluations/summary');
}

// ---------------------------------------------------------------------------
// Chat SSE Streaming Client (POST /chat/stream) + HITL Approval (POST /chat/approve)
// ---------------------------------------------------------------------------
export async function approveHitlAction(actionId, decision, editedParams = null) {
  if (demoMode) {
    await new Promise((r) => setTimeout(r, 450));
    return {
      action_id: actionId,
      decision,
      receipt:
        decision === 'approved'
          ? 'Issue KEY-402 created in Jira project FINOPS and logged to immutable audit trail.'
          : 'Action rejected by authorized operator. No external mutation executed.',
      params: editedParams,
    };
  }
  return apiRequest('/chat/approve', {
    method: 'POST',
    body: { action_id: actionId, decision, params: editedParams },
  });
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function runDemoChatStream(question, handlers) {
  const q = question.toLowerCase();

  if (q.includes('abstain') || q.includes('mars') || q.includes('2029') || q.includes('unverified')) {
    handlers.onEvent('stage', { stage: 'routing', detail: 'Classifying intent & checking sources...' });
    await delay(240);
    handlers.onEvent('reasoning', {
      node: 'pii_guard',
      summary: 'Presidio scan clean (0 entities masked)',
      duration_ms: 14,
    });
    handlers.onEvent('stage', {
      stage: 'searching_documents',
      detail: 'Reranking 25 contextual chunks via BAAI/bge-reranker-large...',
    });
    await delay(320);
    handlers.onEvent('reasoning', {
      node: 'document_agent',
      summary: 'Top-6 chunks scored below 0.42 semantic threshold; triggered SQL handoff',
      duration_ms: 312,
    });
    handlers.onEvent('stage', {
      stage: 'crag_verifying',
      detail: '3-Step CRAG evaluating claim-to-span coverage...',
    });
    await delay(280);
    handlers.onEvent('reasoning', {
      node: 'crag_verifier',
      summary: 'Calibrated Abstention triggered: 0 verified spans support requested 2029 projection',
      duration_ms: 148,
    });
    handlers.onEvent('done', {
      session_id: 'sess_demo_abstain',
      agents_used: ['documents', 'database'],
      both_mode: 'parallel',
      crag_score: 0.21,
      verified_claims: 0,
      abstained: true,
      abstention_reason:
        'Connected Q3 2026 PDFs and ERP purchase_orders tables contain no verified records or forecasts matching this query. Cross-chunk synthesis was blocked to prevent parametric hallucination.',
    });
    return;
  }

  if (q.includes('jira') || q.includes('ticket') || q.includes('create') || q.includes('bug')) {
    handlers.onEvent('stage', { stage: 'routing', detail: 'Routing to MCP Tool Runner...' });
    await delay(220);
    handlers.onEvent('reasoning', {
      node: 'supervisor_router',
      summary: 'Detected external write operation (jira_create_issue); invoking HITL Interrupt Gate',
      duration_ms: 82,
    });
    handlers.onEvent('token', {
      text: 'I have prepared a Jira issue for the Q3 EMEA billing variance detected in `EMEA_Subsidiary_Invoices_Q3.pdf` vs. `purchase_orders`. Because this is a write mutation via MCP, operator approval is required before execution.',
    });
    await delay(200);
    handlers.onEvent('approval_request', {
      action_id: `act_${Date.now().toString(36)}`,
      tool: 'jira_create_issue',
      params: {
        project: 'FINOPS',
        issue_type: 'Bug',
        summary: 'Q3 EMEA Vendor Invoice #INV-8841 exceeds PO-2091 by $14,250.00',
        priority: 'High',
        assignee: 'finops-reconciliation',
      },
    });
    handlers.onEvent('done', {
      session_id: 'sess_demo_hitl',
      agents_used: ['api'],
      crag_score: 0.99,
      verified_claims: 2,
      abstained: false,
    });
    return;
  }

  // Default flagship demo: Sequential Multi-Hop (PDF Clause -> Parameterized SQL -> Auto-Chart)
  handlers.onEvent('stage', { stage: 'pii_guard', detail: 'Scanning prompt & loading temporal memory...' });
  await delay(180);
  handlers.onEvent('reasoning', {
    node: 'pii_guard',
    summary: 'Presidio PII scan passed; loaded 3 active temporal rules (valid_to IS NULL)',
    duration_ms: 19,
  });

  handlers.onEvent('stage', {
    stage: 'multihop_handoff',
    detail: 'Hop 1: Extracting late-delivery penalty rate from Q3_2026_Vendor_SLA_Master.pdf...',
  });
  await delay(320);
  handlers.onEvent('reasoning', {
    node: 'document_agent',
    summary: 'RRF + bge-reranker-large matched Clause 4.2.1 (p.7): penalty_rate_pct = 2.0%, grace_days = 5',
    duration_ms: 284,
  });

  handlers.onEvent('stage', {
    stage: 'database_exec',
    detail: 'Hop 2: Parameterizing ERP SQL + sqlglot AST 5-gate verification...',
  });
  await delay(340);
  handlers.onEvent('reasoning', {
    node: 'database_agent',
    summary: 'sqlglot AST passed (SELECT-only, join_safety OK, rapidfuzz grounded); 4 regional rows returned',
    duration_ms: 196,
  });

  const sqlPayload = {
    query: `SELECT
  region,
  COUNT(*) AS delayed_pos,
  ROUND(SUM(po_amount * 0.02), 2) AS total_penalty_usd
FROM purchase_orders
WHERE delivered_at > expected_eta + INTERVAL '5 days'
  AND tenant_id <> 'test_staging'
GROUP BY region
ORDER BY total_penalty_usd DESC
LIMIT 10;`,
    row_count: 4,
    rows: [
      { region: 'EMEA', delayed_pos: 19, total_penalty_usd: 48250 },
      { region: 'North America', delayed_pos: 14, total_penalty_usd: 36900 },
      { region: 'APAC', delayed_pos: 9, total_penalty_usd: 21400 },
      { region: 'LATAM', delayed_pos: 5, total_penalty_usd: 11850 },
    ],
  };
  handlers.onEvent('sql', sqlPayload);

  handlers.onEvent('chart_spec', {
    type: 'bar',
    title: 'Q3 Late-Delivery Penalties by Region (USD)',
    xKey: 'region',
    yKeys: ['total_penalty_usd'],
    data: sqlPayload.rows,
  });

  handlers.onEvent('stage', {
    stage: 'crag_verifying',
    detail: '3-Step CRAG verifying claim-to-span bindings & stitching guard...',
  });
  await delay(240);
  handlers.onEvent('reasoning', {
    node: 'crag_verifier',
    summary: '3-Step CRAG passed (Faithfulness 0.98, 4/4 numeric claims bound, 0 stitching violations)',
    duration_ms: 118,
  });

  const answerText =
    'Per **Clause 4.2.1** of `Q3_2026_Vendor_SLA_Master.pdf` (Page 7), shipments exceeding the **5-business-day grace period** incur a **2.0% late-delivery penalty**.\n\nApplying this grounded parameter across the production ERP `purchase_orders` table (excluding `test_staging` per your active episodic rule), total Q3 accrued penalties equal **$118,400.00** across **47 delayed purchase orders**, led by **EMEA ($48,250.00)** and **North America ($36,900.00)**.';

  const words = answerText.split(' ');
  for (let i = 0; i < words.length; i += 4) {
    handlers.onEvent('token', { text: (i === 0 ? '' : ' ') + words.slice(i, i + 4).join(' ') });
    await delay(28);
  }

  handlers.onEvent('citations', {
    items: [
      {
        doc_id: 'doc_v91',
        filename: 'Q3_2026_Vendor_SLA_Master.pdf',
        page: 7,
        image_id: 'img_v91_p7',
        span_verified: true,
        context_header: '[Doc: Q3_2026_Vendor_SLA_Master.pdf | Section: 4.2 Late-Delivery Remedies | Page 7]',
        excerpt:
          'Clause 4.2.1: Shipments arriving more than five (5) business days past the contracted ETA incur a late-delivery penalty of 2.0% of gross invoice value.',
      },
      {
        doc_id: 'doc_f42',
        filename: 'EMEA_Subsidiary_Invoices_Q3.pdf',
        page: 14,
        image_id: 'img_f42_p14',
        span_verified: true,
        context_header: '[Doc: EMEA_Subsidiary_Invoices_Q3.pdf | Section: Delayed Shipment Summary | Page 14]',
        excerpt: 'EMEA Q3 delayed vendor shipments totaled 19 POs eligible for SLA credit recovery.',
      },
    ],
  });

  handlers.onEvent('done', {
    session_id: 'sess_demo_multihop',
    agents_used: ['documents', 'database'],
    both_mode: 'sequential',
    crag_score: 0.98,
    verified_claims: 4,
    abstained: false,
    ttft_ms: 617,
  });
}

export async function streamChat({ question, sessionId, onEvent, signal, retryOn401 = true }) {
  if (demoMode) {
    return runDemoChatStream(question, { onEvent });
  }

  const headers = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const res = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    credentials: 'include',
    headers,
    body: JSON.stringify({ message: question, question, session_id: sessionId || undefined }),
    signal,
  });

  if (res.status === 401 && retryOn401) {
    const refreshed = await silentRefresh();
    if (refreshed && refreshed.access_token) {
      return streamChat({ question, sessionId, onEvent, signal, retryOn401: false });
    }
  }

  if (!res.ok) {
    let detail = `Stream error (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split('\n\n');
    buffer = frames.pop() || '';

    for (const frame of frames) {
      let eventName = 'message';
      const dataLines = [];
      for (const line of frame.split('\n')) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length === 0) continue;
      const raw = dataLines.join('\n');
      try {
        const parsed = JSON.parse(raw);
        onEvent(eventName, parsed);
      } catch {
        onEvent(eventName, { text: raw });
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Widget Studio Remote Configuration API
// ---------------------------------------------------------------------------
export async function getWidgetConfig() {
  if (demoMode) {
    return {
      company_id: DEMO_STORE.user.company_id,
      company_name: 'NexusIQ Demo',
      branding: {
        bot_name: 'NexusIQ Assistant',
        primary_color: '#2563EB',
        theme: 'light',
        position: 'right',
        launcher_icon: 'orb',
        avatar_url: '',
      },
      behavior: {
        welcome_message: 'Hi! Ask me anything about our documents, policies, or support.',
        starter_questions: ['How many sick leaves are allowed?', 'What is the refund policy?'],
        auto_open: false,
      },
      agent_scope: { allowed_routes: ['conversation', 'documents'] },
    };
  }
  return apiRequest('/external/widget-config');
}

export async function saveWidgetConfig(payload) {
  if (demoMode) {
    return {
      company_id: DEMO_STORE.user.company_id,
      company_name: 'NexusIQ Demo',
      ...payload,
    };
  }
  return apiRequest('/external/widget-config', {
    method: 'PUT',
    body: payload,
  });
}
