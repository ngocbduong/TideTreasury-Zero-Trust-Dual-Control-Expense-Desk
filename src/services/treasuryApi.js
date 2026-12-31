// Headless API Client for TideTreasury v2.0 FastAPI Backend (zero React/UI coupling)

import { authorizedFetch } from "./session.js";

export class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** Without an `actorId` the request is anonymous. */
async function send(path, options = {}) {
  let resp;
  try {
    resp = await (options.actorId ? authorizedFetch(path, options) : fetch(path, options));
  } catch (err) {
    const offline = err instanceof TypeError; // what fetch throws when nothing answers
    throw new ApiError(offline ? "Cannot reach the backend. Start it on port 8000." : err.message, 0);
  }
  if (resp.ok) return resp;

  const detail = (await resp.json().catch(() => null))?.detail;
  if (typeof detail === "string") throw new ApiError(detail, resp.status);
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{ loc: ["body", "amount"], msg }]
    throw new ApiError(detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join("; "), resp.status);
  }
  // The dev proxy answers 5xx without a JSON body when the backend is down
  const fallback = resp.status >= 500 ? "Backend unavailable or failing. Check port 8000." : `HTTP ${resp.status}`;
  throw new ApiError(detail?.message || fallback, resp.status, detail?.code);
}

async function apiRequest(path, { method = "GET", actorId = "approver-auditor", body, headers = {} } = {}) {
  const resp = await send(path, {
    method,
    actorId,
    headers: {
      ...(body !== undefined && { "Content-Type": "application/json" }),
      ...headers,
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  return resp.json();
}

async function apiUpload(path, formData, actorId = "approver-auditor") {
  const resp = await send(path, {
    method: "POST",
    actorId,
    body: formData,
  });
  return resp.json();
}

export const treasuryApi = {
  me: () => apiRequest("/api/me"),
  health: () => send("/api/health").then((resp) => resp.json()),
  listExpenses: (actorId) => apiRequest("/api/expenses", { actorId }),
  submitExpense: (expense, idempotencyKey, actorId) =>
    apiRequest("/api/expenses", {
      method: "POST",
      actorId,
      headers: { "Idempotency-Key": idempotencyKey },
      body: expense,
    }),
  signExpense: (expenseId, signature, seen, actorId) =>
    apiRequest(`/api/expenses/${encodeURIComponent(expenseId)}/sign`, {
      method: "POST",
      actorId,
      body: { signature, log_seq: seen.seq, log_hash: seen.hash },
    }),
  listSigningKeys: (actorId) => apiRequest("/api/signing-keys", { actorId }),
  /** `replacement` is made with the person's P-256 key when the new key replaces it. */
  enrolSigningKey: (publicKey, proof, replacement, actorId) =>
    apiRequest("/api/signing-keys", { method: "POST", actorId, body: { public_key: publicKey, proof, replacement } }),
  revokeSigningKey: (keyId, signature, actorId) =>
    apiRequest(`/api/signing-keys/${encodeURIComponent(keyId)}/revoke`, { method: "POST", actorId, body: { signature } }),
  /** From entry `since` on. */
  listLedgerPayloads: (actorId, since = 1) => apiRequest(`/api/audit/payloads?since=${since}`, { actorId }),
  rejectExpense: (expenseId, reason, actorId) =>
    apiRequest(`/api/expenses/${encodeURIComponent(expenseId)}/reject`, { method: "POST", actorId, body: { reason } }),
  sourceInvoice: (expenseId, actorId) => apiRequest(`/api/expenses/${encodeURIComponent(expenseId)}/invoice`, { actorId }),
  agentStatus: (actorId) => apiRequest("/api/agent/status", { actorId }),
  listDrafts: (actorId) => apiRequest("/api/agent/drafts", { actorId }),
  createDraft: (file, actorId) => {
    const fd = new FormData();
    fd.append("file", file);
    return apiUpload("/api/agent/drafts", fd, actorId);
  },
  confirmDraft: (draftId, body, actorId) =>
    apiRequest(`/api/agent/drafts/${encodeURIComponent(draftId)}/confirm`, { method: "POST", actorId, body }),
  discardDraft: (draftId, actorId) =>
    apiRequest(`/api/agent/drafts/${encodeURIComponent(draftId)}/discard`, { method: "POST", actorId }),
  approvalMatrix: (actorId) => apiRequest("/api/policy/matrix", { actorId }),
  previewQuorum: (amount, priority, actorId) =>
    apiRequest(`/api/policy/quorum?${new URLSearchParams({ amount, priority })}`, { actorId }),
  listLedger: (actorId) => apiRequest("/api/audit/ledger", { actorId }),
  scanSapSod: (csvContent, actorId) =>
    apiRequest("/api/scanner/sap-sod", { method: "POST", actorId, body: { csv_content: csvContent } }),
  scanJournalEntries: (csvContent, performanceMateriality, clearlyTrivial, actorId) =>
    apiRequest("/api/scanner/journal-entries", {
      method: "POST",
      actorId,
      body: {
        csv_content: csvContent,
        performance_materiality: Number(performanceMateriality) || 10000.0,
        clearly_trivial: Number(clearlyTrivial) || 500.0,
      },
    }),
  listExpectedPatterns: (actorId) => apiRequest("/api/scanner/expected-patterns", { actorId }),
  addExpectedPattern: (patternType, patternValue, reason, actorId) =>
    apiRequest("/api/scanner/expected-patterns", {
      method: "POST",
      actorId,
      body: { pattern_type: patternType, pattern_value: patternValue, reason },
    }),
  deleteExpectedPattern: (patternId, actorId) =>
    apiRequest(`/api/scanner/expected-patterns/${encodeURIComponent(patternId)}`, {
      method: "DELETE",
      actorId,
    }),
  runAuditSampling: (csvContent, sampleSize, actorId) =>
    apiRequest("/api/scanner/audit-sampling", {
      method: "POST",
      actorId,
      body: { csv_content: csvContent, sample_size: sampleSize, seed: 42 },
    }),
  runAnalyticalReview: (csvContent, benchmark, pctThreshold, actorId) =>
    apiRequest("/api/planning/analytical-review", {
      method: "POST",
      actorId,
      body: {
        csv_content: csvContent,
        benchmark: benchmark || "revenue",
        pct_threshold: Number(pctThreshold) || 15.0,
      },
    }),
  runCycleAudit: (csvContent, performanceMateriality, clearlyTrivial, fiscalYearEnd, selectedCycles, actorId) =>
    apiRequest("/api/audit/cycles/analyze", {
      method: "POST",
      actorId,
      body: {
        csv_content: csvContent,
        performance_materiality: Number(performanceMateriality) || 10000.0,
        clearly_trivial: Number(clearlyTrivial) || 500.0,
        fiscal_year_end: fiscalYearEnd || "2026-12-31",
        selected_cycles: selectedCycles && selectedCycles.length > 0 ? selectedCycles : null,
      },
    }),
  verifyLedger: (actorId) => apiRequest("/api/audit/verify", { actorId }),
  uploadPlanningFile: (file, benchmark, pctThreshold, actorId) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("benchmark", benchmark || "revenue");
    fd.append("pct_threshold", String(Number(pctThreshold) || 15));
    return apiUpload("/api/upload/planning/analytical-review", fd, actorId);
  },
  uploadCycleFile: (file, performanceMateriality, clearlyTrivial, fiscalYearEnd, selectedCycles, actorId) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("performance_materiality", String(Number(performanceMateriality) || 10000));
    fd.append("clearly_trivial", String(Number(clearlyTrivial) || 500));
    fd.append("fiscal_year_end", fiscalYearEnd || "2026-12-31");
    if (selectedCycles && selectedCycles.length > 0) {
      fd.append("selected_cycles", selectedCycles.join("|"));
    }
    return apiUpload("/api/upload/audit/cycles/analyze", fd, actorId);
  },
  uploadJournalFile: (file, performanceMateriality, clearlyTrivial, sampleSize, actorId) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("performance_materiality", String(Number(performanceMateriality) || 10000));
    fd.append("clearly_trivial", String(Number(clearlyTrivial) || 500));
    fd.append("sample_size", String(Number(sampleSize) || 5));
    return apiUpload("/api/upload/scanner/journal-entries", fd, actorId);
  },
  uploadSodFile: (file, actorId) => {
    const fd = new FormData();
    fd.append("file", file);
    return apiUpload("/api/upload/scanner/sap-sod", fd, actorId);
  },
  vouchDocument: ({ file, expectedDocNumber, expectedAmount, expectedDate, expectedIban, ocrTextOverride }, actorId) => {
    const fd = new FormData();
    fd.append("expected_doc_number", expectedDocNumber);
    fd.append("expected_amount", String(Number(expectedAmount) || 0));
    if (expectedDate) fd.append("expected_date", expectedDate);
    if (expectedIban) fd.append("expected_iban", expectedIban);
    if (ocrTextOverride) fd.append("ocr_text_override", ocrTextOverride);
    if (file) fd.append("file", file);
    return apiUpload("/api/vouching/verify", fd, actorId);
  },
  vouchBatchDocuments: (musSamples, files, actorId) => {
    const fd = new FormData();
    fd.append("mus_samples_json", JSON.stringify(musSamples));
    for (const f of files) {
      fd.append("files", f);
    }
    return apiUpload("/api/vouching/batch", fd, actorId);
  },
  downloadEvidence: async (fmt, actorId) => {
    const resp = await send(`/api/audit/export?fmt=${encodeURIComponent(fmt)}`, { actorId });
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `tidetreasury_workpaper.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
