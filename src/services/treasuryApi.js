// Headless API Client for TideTreasury v2.0 FastAPI Backend (zero React/UI coupling)

const ACTOR_TOKENS = {
  "approver-ceo": "token-ceo",
  "approver-cfo": "token-cfo",
  "approver-cco": "token-cco",
  "approver-auditor": "token-auditor",
  "requester-alice": "token-alice",
  "requester-james": "token-james",
  "admin-rogue": "token-rogue",
};

export function resolveBearerToken(actorId) {
  return ACTOR_TOKENS[actorId] || "token-auditor";
}

async function apiRequest(path, { method = "GET", actorId = "approver-auditor", body } = {}) {
  const headers = {
    Authorization: `Bearer ${resolveBearerToken(actorId)}`,
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const resp = await fetch(path, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errJson = await resp.json();
      detail = typeof errJson.detail === "string" ? errJson.detail : errJson.detail?.message || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return resp.json();
}

export const treasuryApi = {
  health: () => fetch("/api/health").then((r) => (r.ok ? r.json() : Promise.reject(new Error("Backend offline")))),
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
  downloadEvidence: async (fmt, actorId) => {
    const resp = await fetch(`/api/audit/export?fmt=${encodeURIComponent(fmt)}`, {
      headers: { Authorization: `Bearer ${resolveBearerToken(actorId)}` },
    });
    if (!resp.ok) throw new Error(`Export failed (HTTP ${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `tidetreasury_workpaper.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
