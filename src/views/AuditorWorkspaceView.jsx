// End-User-First Auditor Workspace (CFO / Internal & External Auditors)
// Pure presentation layer consuming headless `useAuditScanner` hook

import React, { useState } from "react";
import {
  useAuditScanner,
  ALL_IFRS_CYCLES,
  SAMPLE_TRIAL_BALANCE_CSV,
  SAMPLE_CYCLE_TRANSACTIONS_CSV,
  SAMPLE_SAP_SOD_CSV,
  SAMPLE_SAP_JOURNAL_CSV,
} from "../controllers/useAuditScanner.js";

const SEVERITY_COLORS = {
  CRITICAL: { bg: "rgba(239, 68, 68, 0.14)", color: "#dc2626", border: "rgba(239, 68, 68, 0.4)" },
  FAIL: { bg: "rgba(239, 68, 68, 0.14)", color: "#dc2626", border: "rgba(239, 68, 68, 0.4)" },
  HIGH: { bg: "rgba(245, 158, 11, 0.14)", color: "#d97706", border: "rgba(245, 158, 11, 0.4)" },
  WARNING: { bg: "rgba(245, 158, 11, 0.14)", color: "#d97706", border: "rgba(245, 158, 11, 0.4)" },
  MEDIUM: { bg: "rgba(59, 130, 246, 0.14)", color: "#2563eb", border: "rgba(59, 130, 246, 0.4)" },
  LOW: { bg: "rgba(16, 185, 129, 0.14)", color: "#059669", border: "rgba(16, 185, 129, 0.4)" },
  PASS: { bg: "rgba(16, 185, 129, 0.14)", color: "#059669", border: "rgba(16, 185, 129, 0.4)" },
  MATCHED: { bg: "rgba(16, 185, 129, 0.14)", color: "#059669", border: "rgba(16, 185, 129, 0.4)" },
  MISMATCH: { bg: "rgba(239, 68, 68, 0.14)", color: "#dc2626", border: "rgba(239, 68, 68, 0.4)" },
  MISSING_SUPPORT: { bg: "rgba(245, 158, 11, 0.14)", color: "#d97706", border: "rgba(245, 158, 11, 0.4)" },
  NEEDS_REVIEW: { bg: "rgba(245, 158, 11, 0.14)", color: "#d97706", border: "rgba(245, 158, 11, 0.4)" },
  NORMAL: { bg: "rgba(16, 185, 129, 0.10)", color: "#059669", border: "rgba(16, 185, 129, 0.35)" },
  "N/A": { bg: "rgba(148, 163, 184, 0.12)", color: "#94a3b8", border: "rgba(148, 163, 184, 0.3)" },
  NOT_TESTED: { bg: "rgba(148, 163, 184, 0.12)", color: "#94a3b8", border: "rgba(148, 163, 184, 0.3)" },
};

const ASSERTION_COLS = [
  "Existence/Occurrence",
  "Completeness",
  "Accuracy",
  "Cut-off",
  "Valuation",
  "Classification",
];

function SeverityBadge({ level, label }) {
  const s = SEVERITY_COLORS[level] || SEVERITY_COLORS.MEDIUM;
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: "999px",
        fontSize: "0.75rem",
        fontWeight: 700,
        backgroundColor: s.bg,
        color: s.color,
        border: `1px solid ${s.border}`,
      }}
    >
      {label || level}
    </span>
  );
}

export function AuditorWorkspaceView({ currentActorId, engineerMode }) {
  const {
    loading,
    error,
    planningReport,
    cycleReport,
    selectedCycles,
    toggleCycle,
    selectAllCycles,
    clearCycles,
    syncHighRiskFromPlanning,
    benchmark,
    setBenchmark,
    pctThreshold,
    setPctThreshold,
    fiscalYearEnd,
    setFiscalYearEnd,
    activePM,
    activeCTT,
    sodReport,
    jetReport,
    expectedPatterns,
    samplingReport,
    vouchingReport,
    setVouchingReport,
    vouchPreviewUrl,
    batchVouchingReport,
    ledgerIntegrity,
    sampleSize,
    setSampleSize,
    runPlanningReview,
    runCycleAudit,
    runSodScan,
    runJournalSuite,
    runVouching,
    runBatchVouching,
    runSampleBatchVouching,
    markAsExpectedPattern,
    removeExpectedPattern,
    handleFileUpload,
    exportWorkpaper,
  } = useAuditScanner(currentActorId);

  const [subTab, setSubTab] = useState("planning");
  const [selectedCycle, setSelectedCycle] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [findingsPage, setFindingsPage] = useState(1);
  const [vouchDocNo, setVouchDocNo] = useState("BKPF-0001");
  const [vouchAmount, setVouchAmount] = useState("50000");
  const [vouchDate, setVouchDate] = useState("2026-12-30");
  const [vouchIban, setVouchIban] = useState("NL91ABNA0417164300");
  const PAGE_SIZE = 25;

  const totalFindings = (sodReport?.findings_count || 0) + (jetReport?.findings_count || 0);
  const totalCriticalHigh =
    (sodReport?.critical_count || 0) +
    (sodReport?.high_count || 0) +
    (jetReport?.critical_count || 0) +
    (jetReport?.high_count || 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
      {/* Executive Header & Export Bar */}
      <div
        className="card"
        style={{
          padding: "20px",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: "1.2rem" }}>
            Auditor Workspace — SAP / ERP Risk & Sampling Desk
          </h2>
          <p style={{ margin: "4px 0 0", opacity: 0.78, fontSize: "0.9rem" }}>
            Upload SAP CSV exports to run automated Segregation of Duties (SoD), Journal Entry Testing, and Monetary Unit Sampling — 100% local &amp; Zero-LLM.
          </p>
        </div>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            onClick={() => exportWorkpaper("csv")}
            disabled={loading}
          >
            Download CSV Workpaper
          </button>
          <button
            className="btn btn-primary"
            onClick={() => exportWorkpaper("json")}
            disabled={loading}
          >
            Export Audit Evidence Pack
          </button>
        </div>
      </div>

      {/* Error Banner */}
      {error && (
        <div
          className="card"
          style={{
            padding: "14px 18px",
            border: "1px solid rgba(239, 68, 68, 0.5)",
            backgroundColor: "rgba(239, 68, 68, 0.08)",
            color: "#dc2626",
            fontSize: "0.9rem",
          }}
        >
          <strong>Connection Notice:</strong> {error}
        </div>
      )}

      {/* Upload / Quick Demo Action Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "14px" }}>
        <div className="card" style={{ padding: "18px" }}>
          <h3 style={{ margin: "0 0 6px", fontSize: "1rem" }}>0. Planning &amp; Variance Review (Trial Balance CY vs PY)</h3>
          <p style={{ margin: "0 0 12px", fontSize: "0.85rem", opacity: 0.75 }}>
            Checks Debit/Credit &amp; Roll-Forward integrity, computes Materiality (OM/PM/CTT), runs Flux &amp; Ratio analysis (DSO/DIO/DPO), and recommends In-Scope Audit Cycles (ISA 315/320/520).
          </p>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "10px", flexWrap: "wrap" }}>
            <label style={{ fontSize: "0.82rem" }}>
              Benchmark:{" "}
              <select
                value={benchmark}
                onChange={(e) => setBenchmark(e.target.value)}
                style={{ padding: "4px 6px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
              >
                <option value="revenue">Revenue (1%)</option>
                <option value="pbt">Pre-Tax Profit (5%)</option>
                <option value="total_assets">Total Assets (1%)</option>
              </select>
            </label>
            <label style={{ fontSize: "0.82rem" }}>
              Flux %:{" "}
              <input
                type="number"
                min={5}
                max={100}
                value={pctThreshold}
                onChange={(e) => setPctThreshold(Number(e.target.value) || 15)}
                style={{ width: "54px", padding: "4px 6px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
              />
            </label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => {
                setSubTab("planning");
                handleFileUpload(e.target.files?.[0], "planning");
              }}
              style={{ fontSize: "0.82rem" }}
            />
          </div>
          <button
            className="btn btn-primary"
            disabled={loading}
            onClick={() => {
              setSubTab("planning");
              runPlanningReview(SAMPLE_TRIAL_BALANCE_CSV);
            }}
          >
            {loading ? "Analyzing..." : "Run Sample Trial Balance Review"}
          </button>
        </div>

        <div className="card" style={{ padding: "18px" }}>
          <h3 style={{ margin: "0 0 6px", fontSize: "1rem" }}>1. Full-IFRS 12-Cycle &amp; Assertions Audit (BS / P&amp;L / CF)</h3>
          <p style={{ margin: "0 0 8px", fontSize: "0.85rem", opacity: 0.75 }}>
            Tick the IFRS cycles you want to audit (PM €{activePM.toLocaleString()}), then drill into each cycle&apos;s submenu.
          </p>
          <div style={{ display: "flex", gap: "6px", marginBottom: "8px", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={selectAllCycles}>
              Select All ({ALL_IFRS_CYCLES.length})
            </button>
            <button type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={clearCycles}>
              Clear
            </button>
            {planningReport && (
              <button type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={syncHighRiskFromPlanning}>
                Tick High-Risk from Step 0
              </button>
            )}
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))",
              gap: "4px 8px",
              maxHeight: "130px",
              overflowY: "auto",
              padding: "8px",
              marginBottom: "10px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              fontSize: "0.78rem",
            }}
          >
            {ALL_IFRS_CYCLES.map((cyc) => (
              <label key={cyc} style={{ display: "flex", alignItems: "center", gap: "6px", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={selectedCycles.includes(cyc)}
                  onChange={() => toggleCycle(cyc)}
                />
                <span>{cyc}</span>
              </label>
            ))}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "10px", flexWrap: "wrap" }}>
            <label style={{ fontSize: "0.82rem" }}>
              FYE:{" "}
              <input
                type="date"
                value={fiscalYearEnd}
                onChange={(e) => setFiscalYearEnd(e.target.value)}
                style={{ padding: "4px 6px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
              />
            </label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => {
                setSubTab("cycles");
                handleFileUpload(e.target.files?.[0], "cycles");
              }}
              style={{ fontSize: "0.82rem" }}
            />
          </div>
          <button
            className="btn btn-primary"
            disabled={loading || selectedCycles.length === 0}
            onClick={() => {
              setSelectedCycle("ALL");
              setSubTab("cycles");
              runCycleAudit(SAMPLE_CYCLE_TRANSACTIONS_CSV);
            }}
          >
            {loading ? "Testing..." : `Run Audit on ${selectedCycles.length} Selected Cycle(s)`}
          </button>
        </div>

        <div className="card" style={{ padding: "18px" }}>
          <h3 style={{ margin: "0 0 6px", fontSize: "1rem" }}>2. General Ledger &amp; Sampling (BKPF / BSEG)</h3>
          <p style={{ margin: "0 0 12px", fontSize: "0.85rem", opacity: 0.75 }}>
            Detects weekend/off-hours postings, split payouts, sequence gaps, duplicates, Benford anomalies, and builds your MUS sample.
          </p>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "10px", flexWrap: "wrap" }}>
            <label style={{ fontSize: "0.85rem" }}>
              MUS Sample Size:{" "}
              <input
                type="number"
                min={1}
                max={100}
                value={sampleSize}
                onChange={(e) => setSampleSize(Number(e.target.value) || 5)}
                style={{ width: "64px", padding: "4px 6px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
              />
            </label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => handleFileUpload(e.target.files?.[0], "journal")}
              style={{ fontSize: "0.82rem" }}
            />
          </div>
          <button
            className="btn btn-primary"
            disabled={loading}
            onClick={() => {
              setSubTab("journal");
              runJournalSuite(SAMPLE_SAP_JOURNAL_CSV);
            }}
          >
            {loading ? "Scanning..." : "Run Sample SAP Ledger Audit"}
          </button>
        </div>

        <div className="card" style={{ padding: "18px" }}>
          <h3 style={{ margin: "0 0 6px", fontSize: "1rem" }}>3. User Access Conflicts (SAP USR02 / T-Codes)</h3>
          <p style={{ margin: "0 0 12px", fontSize: "0.85rem", opacity: 0.75 }}>
            Identifies employees holding conflicting SAP permissions (e.g. Vendor Creation + Payment Execution).
          </p>
          <div style={{ marginBottom: "10px" }}>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => handleFileUpload(e.target.files?.[0], "sod")}
              style={{ fontSize: "0.82rem" }}
            />
          </div>
          <button
            className="btn btn-secondary"
            disabled={loading}
            onClick={() => {
              setSubTab("sod");
              runSodScan(SAMPLE_SAP_SOD_CSV);
            }}
          >
            {loading ? "Scanning..." : "Run Sample SAP SoD Scan"}
          </button>
        </div>
      </div>

      {/* Plain-English Executive KPI Strip */}
      {(sodReport || jetReport || samplingReport) && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "12px" }}>
          <div className="card" style={{ padding: "14px 16px" }}>
            <div style={{ fontSize: "0.78rem", opacity: 0.7 }}>Total Book Value</div>
            <div style={{ fontSize: "1.35rem", fontWeight: 700, marginTop: "4px" }}>
              {samplingReport ? `€${samplingReport.total_book_value.toLocaleString()}` : "—"}
            </div>
          </div>
          <div className="card" style={{ padding: "14px 16px" }}>
            <div style={{ fontSize: "0.78rem", opacity: 0.7 }}>Total Audit Findings</div>
            <div style={{ fontSize: "1.35rem", fontWeight: 700, marginTop: "4px" }}>
              {totalFindings} <span style={{ fontSize: "0.85rem", color: "#dc2626" }}>({totalCriticalHigh} High/Crit)</span>
            </div>
          </div>
          <div className="card" style={{ padding: "14px 16px" }}>
            <div style={{ fontSize: "0.78rem", opacity: 0.7 }}>MUS Sample Selected</div>
            <div style={{ fontSize: "1.35rem", fontWeight: 700, marginTop: "4px" }}>
              {samplingReport ? `${samplingReport.mus_sample.selected_count} docs` : "—"}
            </div>
          </div>
          <div className="card" style={{ padding: "14px 16px" }}>
            <div style={{ fontSize: "0.78rem", opacity: 0.7 }}>Audit Ledger Integrity</div>
            <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "6px", color: ledgerIntegrity?.valid ? "#059669" : "#dc2626" }}>
              {ledgerIntegrity ? (ledgerIntegrity.valid ? "Verified (Immutable)" : "Tampered") : "—"}
            </div>
          </div>
        </div>
      )}

      {/* Results Sub-Tabs */}
      {(planningReport || cycleReport || sodReport || jetReport || samplingReport || vouchingReport) && (
        <div className="card" style={{ padding: "18px" }}>
          <div style={{ display: "flex", gap: "8px", marginBottom: "16px", flexWrap: "wrap" }}>
            <button className={`tab-btn ${subTab === "planning" ? "active" : ""}`} onClick={() => setSubTab("planning")}>
              Planning &amp; Scoping ({planningReport?.significant_variances_count || 0} flags)
            </button>
            <button className={`tab-btn ${subTab === "cycles" ? "active" : ""}`} onClick={() => setSubTab("cycles")}>
              Cycles &amp; Assertions ({cycleReport?.findings_count || 0})
            </button>
            <button className={`tab-btn ${subTab === "journal" ? "active" : ""}`} onClick={() => setSubTab("journal")}>
              Journal Anomalies ({jetReport?.findings_count || 0})
            </button>
            <button className={`tab-btn ${subTab === "sampling" ? "active" : ""}`} onClick={() => setSubTab("sampling")}>
              MUS Sample &amp; Stratification ({samplingReport?.mus_sample?.selected_count || 0})
            </button>
            <button className={`tab-btn ${subTab === "vouching" ? "active" : ""}`} onClick={() => setSubTab("vouching")}>
              OCR Vouching (ISA 500)
            </button>
            <button className={`tab-btn ${subTab === "sod" ? "active" : ""}`} onClick={() => setSubTab("sod")}>
              SAP Access Conflicts ({sodReport?.findings_count || 0})
            </button>
          </div>

          {subTab === "cycles" && cycleReport && (
            <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
              {/* Cycle Audit KPI Strip */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "10px" }}>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Active PM / CTT Threshold</div>
                  <div style={{ fontSize: "1.05rem", fontWeight: 700, marginTop: "4px", color: "#2563eb" }}>
                    €{cycleReport.performance_materiality.toLocaleString()} / €{cycleReport.clearly_trivial.toLocaleString()}
                  </div>
                </div>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Material Findings (&ge; PM)</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "#dc2626" }}>
                    {cycleReport.material_findings_count} <span style={{ fontSize: "0.82rem", opacity: 0.8 }}>/ {cycleReport.findings_count} total</span>
                  </div>
                </div>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Critical Fraud / Cut-off Flags</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "#d97706" }}>
                    {cycleReport.critical_count}
                  </div>
                </div>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Trivial Filtered (&lt; CTT)</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "#059669" }}>
                    {cycleReport.trivial_filtered_count}
                  </div>
                </div>
              </div>

              {/* Cycle Submenu Navigation Bar */}
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", paddingBottom: "8px", borderBottom: "1px solid var(--border-color)" }}>
                <button
                  className={`tab-btn ${selectedCycle === "ALL" ? "active" : ""}`}
                  style={{ fontSize: "0.8rem", padding: "5px 10px" }}
                  onClick={() => setSelectedCycle("ALL")}
                >
                  Overview Matrix ({cycleReport.matrix.length} cycles)
                </button>
                {cycleReport.matrix.map((m) => (
                  <button
                    key={m.audit_cycle}
                    className={`tab-btn ${selectedCycle === m.audit_cycle ? "active" : ""}`}
                    style={{ fontSize: "0.8rem", padding: "5px 10px" }}
                    onClick={() => setSelectedCycle(m.audit_cycle)}
                  >
                    {m.audit_cycle} ({m.findings_count})
                  </button>
                ))}
              </div>

              {/* 7x6 Audit Assertions Coverage Matrix */}
              <div style={{ overflowX: "auto" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
                  <h4 style={{ margin: 0 }}>12&times;6 Full-IFRS Audit Cycles &amp; Assertions Matrix (click a row to filter)</h4>
                  {selectedCycle !== "ALL" && (
                    <button className="btn btn-secondary" style={{ padding: "4px 10px", fontSize: "0.78rem" }} onClick={() => setSelectedCycle("ALL")}>
                      Show All Cycles
                    </button>
                  )}
                </div>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.83rem" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                      <th style={{ padding: "6px" }}>Audit Cycle</th>
                      <th style={{ padding: "6px" }}>FS Scope</th>
                      <th style={{ padding: "6px" }}>Status</th>
                      <th style={{ padding: "6px" }}>Tested</th>
                      {ASSERTION_COLS.map((a) => (
                        <th key={a} style={{ padding: "6px", textAlign: "center" }}>{a}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {cycleReport.matrix.map((m) => (
                      <tr
                        key={m.audit_cycle}
                        onClick={() => setSelectedCycle(selectedCycle === m.audit_cycle ? "ALL" : m.audit_cycle)}
                        style={{
                          borderBottom: "1px solid var(--border-color)",
                          cursor: "pointer",
                          backgroundColor: selectedCycle === m.audit_cycle ? "rgba(59, 130, 246, 0.12)" : "transparent",
                        }}
                      >
                        <td style={{ padding: "6px", fontWeight: 600 }}>{m.audit_cycle}</td>
                        <td style={{ padding: "6px", fontSize: "0.78rem", opacity: 0.8 }}>{m.fs_scope}</td>
                        <td style={{ padding: "6px" }}><SeverityBadge level={m.status} /></td>
                        <td style={{ padding: "6px" }}>{m.entries_tested}</td>
                        {ASSERTION_COLS.map((a) => (
                          <td key={a} style={{ padding: "6px", textAlign: "center" }}>
                            <SeverityBadge level={m.assertion_status[a] || "N/A"} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Substantive Findings List */}
              <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                <h4 style={{ margin: 0 }}>
                  Substantive Test Exceptions {selectedCycle !== "ALL" ? `— ${selectedCycle}` : "(All 12 IFRS Cycles)"}
                </h4>
                {cycleReport.findings
                  .filter((f) => selectedCycle === "ALL" || f.audit_cycle === selectedCycle)
                  .map((f, idx) => (
                    <div
                      key={`${f.rule_id}-${f.doc_number}-${idx}`}
                      style={{
                        padding: "12px 14px",
                        borderRadius: "8px",
                        border: "1px solid var(--border-color)",
                        display: "flex",
                        flexDirection: "column",
                        gap: "4px",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                        <SeverityBadge level={f.severity} />
                        <strong>{f.doc_number}</strong>
                        <span style={{ fontSize: "0.78rem", padding: "2px 7px", borderRadius: "6px", border: "1px solid var(--border-color)" }}>
                          {f.audit_cycle}
                        </span>
                        <span style={{ fontSize: "0.78rem", opacity: 0.85 }}>
                          Assertions: <strong>{f.assertions.join(", ")}</strong>
                        </span>
                        <span style={{ fontSize: "0.78rem", opacity: 0.7 }}>{f.compliance_ref}</span>
                      </div>
                      <div style={{ fontSize: "0.92rem" }}>{f.summary}</div>
                      {engineerMode && (
                        <pre
                          style={{
                            margin: "6px 0 0",
                            padding: "8px",
                            borderRadius: "6px",
                            background: "rgba(15, 23, 42, 0.06)",
                            fontSize: "0.75rem",
                            overflowX: "auto",
                          }}
                        >
                          {JSON.stringify({ rule_id: f.rule_id, material: f.material, details: f.details }, null, 2)}
                        </pre>
                      )}
                    </div>
                  ))}
              </div>

              {engineerMode && (
                <div style={{ fontSize: "0.78rem", opacity: 0.75 }}>
                  Cycle Dataset SHA-256: <code>{cycleReport.input_sha256}</code>
                </div>
              )}
            </div>
          )}

          {subTab === "planning" && planningReport && (
            <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
              {/* Materiality & TB Integrity Strip */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: "10px" }}>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Overall Materiality (OM)</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px" }}>
                    €{planningReport.materiality.overall_materiality.toLocaleString()}
                  </div>
                  <div style={{ fontSize: "0.74rem", opacity: 0.7 }}>
                    {planningReport.materiality.benchmark_pct}% of {planningReport.materiality.benchmark.toUpperCase()}
                  </div>
                </div>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Performance Materiality (PM)</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "#2563eb" }}>
                    €{planningReport.materiality.performance_materiality.toLocaleString()}
                  </div>
                  <div style={{ fontSize: "0.74rem", opacity: 0.7 }}>
                    {Math.round(
                      (planningReport.materiality.performance_materiality /
                        (planningReport.materiality.overall_materiality || 1)) *
                        100
                    )}
                    % of OM (Scoping threshold)
                  </div>
                </div>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Clearly Trivial (CTT)</div>
                  <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px" }}>
                    €{planningReport.materiality.clearly_trivial.toLocaleString()}
                  </div>
                  <div style={{ fontSize: "0.74rem", opacity: 0.7 }}>5% of OM (Posting threshold)</div>
                </div>
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>TB Balance &amp; Roll-Forward</div>
                  <div
                    style={{
                      fontSize: "1.05rem",
                      fontWeight: 700,
                      marginTop: "6px",
                      color:
                        planningReport.integrity.balanced_debits_credits && planningReport.integrity.rollforward_clean
                          ? "#059669"
                          : "#dc2626",
                    }}
                  >
                    {planningReport.integrity.balanced_debits_credits && planningReport.integrity.rollforward_clean
                      ? "Clean (Balanced & Rolled)"
                      : "Integrity Exception"}
                  </div>
                </div>
              </div>

              {/* Automated Audit Scoping (RoMM -> Cycles & Assertions) */}
              <div>
                <h4 style={{ margin: "0 0 8px" }}>Recommended Audit Scoping &amp; Target Assertions (ISA 315)</h4>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.86rem" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                      <th style={{ padding: "6px" }}>Audit Cycle</th>
                      <th style={{ padding: "6px" }}>Risk</th>
                      <th style={{ padding: "6px" }}>In-Scope</th>
                      <th style={{ padding: "6px" }}>Target Assertions</th>
                      <th style={{ padding: "6px" }}>Risk Drivers</th>
                    </tr>
                  </thead>
                  <tbody>
                    {planningReport.scoping.map((s) => (
                      <tr key={s.audit_cycle} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px", fontWeight: 600 }}>{s.audit_cycle}</td>
                        <td style={{ padding: "6px" }}><SeverityBadge level={s.risk_level} /></td>
                        <td style={{ padding: "6px" }}>{s.in_scope ? "Yes" : "No"}</td>
                        <td style={{ padding: "6px" }}>{s.target_assertions.join(", ")}</td>
                        <td style={{ padding: "6px", fontSize: "0.82rem", opacity: 0.85 }}>{s.drivers.join(" • ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Financial Ratios (PY vs CY) */}
              <div>
                <h4 style={{ margin: "0 0 8px" }}>Key Financial Ratios (ISA 520 Analytical Procedures)</h4>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.86rem" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                      <th style={{ padding: "6px" }}>Ratio</th>
                      <th style={{ padding: "6px" }}>PY</th>
                      <th style={{ padding: "6px" }}>CY</th>
                      <th style={{ padding: "6px" }}>Delta</th>
                      <th style={{ padding: "6px" }}>Audit Implication</th>
                    </tr>
                  </thead>
                  <tbody>
                    {planningReport.ratios.map((r) => (
                      <tr key={r.ratio_name} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px", fontWeight: 600 }}>{r.ratio_name}</td>
                        <td style={{ padding: "6px" }}>{r.py_value !== null ? `${r.py_value} ${r.unit}` : "—"}</td>
                        <td style={{ padding: "6px" }}>{r.cy_value !== null ? `${r.cy_value} ${r.unit}` : "—"}</td>
                        <td style={{ padding: "6px", fontWeight: 600, color: r.flagged ? "#d97706" : "#059669" }}>
                          {r.delta !== null ? `${r.delta > 0 ? "+" : ""}${r.delta} ${r.unit}` : "—"}
                        </td>
                        <td style={{ padding: "6px", fontSize: "0.82rem" }}>{r.audit_implication}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Horizontal Flux / Variance Analysis */}
              <div>
                <h4 style={{ margin: "0 0 8px" }}>Horizontal Flux / Variance Analysis (CY vs PY)</h4>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                      <th style={{ padding: "6px" }}>Account</th>
                      <th style={{ padding: "6px" }}>Cycle</th>
                      <th style={{ padding: "6px" }}>PY Closing</th>
                      <th style={{ padding: "6px" }}>CY Closing</th>
                      <th style={{ padding: "6px" }}>Delta (€)</th>
                      <th style={{ padding: "6px" }}>Delta (%)</th>
                      <th style={{ padding: "6px" }}>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {planningReport.flux_analysis.map((f) => (
                      <tr key={f.account_code} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px" }}><strong>{f.account_code}</strong> {f.account_name}</td>
                        <td style={{ padding: "6px" }}>{f.audit_cycle}</td>
                        <td style={{ padding: "6px" }}>€{f.py_closing.toLocaleString()}</td>
                        <td style={{ padding: "6px" }}>€{f.cy_closing.toLocaleString()}</td>
                        <td style={{ padding: "6px" }}>{f.delta_amount >= 0 ? "+" : ""}€{f.delta_amount.toLocaleString()}</td>
                        <td style={{ padding: "6px" }}>{f.delta_pct !== null ? `${f.delta_pct >= 0 ? "+" : ""}${f.delta_pct}%` : "N/A"}</td>
                        <td style={{ padding: "6px" }}><SeverityBadge level={f.severity} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {engineerMode && (
                <div style={{ fontSize: "0.78rem", opacity: 0.75 }}>
                  Trial Balance CSV SHA-256: <code>{planningReport.input_sha256}</code>
                </div>
              )}
            </div>
          )}

          {subTab === "journal" && jetReport && (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              {/* False Positive Reduction KPI Strip */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "10px" }}>
                <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Risk Triage Queue</div>
                  <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "4px", color: "#dc2626" }}>
                    {jetReport.risk_triage?.length || 0} doc(s)
                  </div>
                </div>
                <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Trivial Filtered (&lt; CTT)</div>
                  <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "4px", color: "#059669" }}>
                    {jetReport.trivial_filtered_count || 0}
                  </div>
                </div>
                <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Expected Patterns Suppressed</div>
                  <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "4px", color: "#2563eb" }}>
                    {jetReport.suppressed_count || 0}
                  </div>
                </div>
                <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Active PM / CTT</div>
                  <div style={{ fontSize: "1.02rem", fontWeight: 700, marginTop: "6px" }}>
                    €{(jetReport.performance_materiality || activePM).toLocaleString()} / €{(jetReport.clearly_trivial || activeCTT).toLocaleString()}
                  </div>
                </div>
              </div>

              {/* Prioritized Composite Risk Triage Queue (0-100) */}
              {jetReport.risk_triage && jetReport.risk_triage.length > 0 && (
                <div style={{ overflowX: "auto" }}>
                  <h4 style={{ margin: "0 0 8px" }}>Prioritized Risk Triage Queue (Hybrid Score 0–100 + Materiality)</h4>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.84rem" }}>
                    <thead>
                      <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                        <th style={{ padding: "6px" }}>Score</th>
                        <th style={{ padding: "6px" }}>Document</th>
                        <th style={{ padding: "6px" }}>User &rarr; Account</th>
                        <th style={{ padding: "6px" }}>Amount</th>
                        <th style={{ padding: "6px" }}>Triggered Rules</th>
                        <th style={{ padding: "6px" }}>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {jetReport.risk_triage.map((t) => (
                        <tr key={t.doc_number} style={{ borderBottom: "1px solid var(--border-color)" }}>
                          <td style={{ padding: "6px", whiteSpace: "nowrap" }}>
                            <SeverityBadge level={t.risk_tier} label={`${t.composite_score}/100 ${t.risk_tier}`} />
                          </td>
                          <td style={{ padding: "6px", fontWeight: 600 }}>{t.doc_number}</td>
                          <td style={{ padding: "6px" }}>{t.user_id} &rarr; {t.vendor_or_account}</td>
                          <td style={{ padding: "6px", fontWeight: t.material ? 700 : 400 }}>
                            €{t.amount.toLocaleString()} {t.material ? "(Material)" : ""}
                          </td>
                          <td style={{ padding: "6px", fontSize: "0.78rem", opacity: 0.85 }}>
                            {t.triggered_rules.join(", ")}
                          </td>
                          <td style={{ padding: "6px" }}>
                            <button
                              className="btn btn-secondary"
                              style={{ padding: "3px 8px", fontSize: "0.74rem" }}
                              disabled={loading}
                              onClick={() => markAsExpectedPattern(t.user_id, t.vendor_or_account)}
                            >
                              Mark as Expected
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Active Expected Patterns (Human-in-the-Loop Whitelist) */}
              {expectedPatterns && expectedPatterns.length > 0 && (
                <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: "6px" }}>
                    Active Expected Patterns (Human-in-the-Loop Whitelist — Logged Immutably)
                  </div>
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                    {expectedPatterns.map((p) => (
                      <span
                        key={p.id}
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "6px",
                          padding: "3px 9px",
                          borderRadius: "999px",
                          fontSize: "0.76rem",
                          border: "1px solid var(--border-color)",
                        }}
                      >
                        <code>{p.pattern_value}</code>
                        <button
                          type="button"
                          onClick={() => removeExpectedPattern(p.id)}
                          style={{
                            background: "transparent",
                            border: "none",
                            color: "#dc2626",
                            cursor: "pointer",
                            fontWeight: 700,
                            padding: 0,
                          }}
                          title="Remove from whitelist"
                        >
                          &times;
                        </button>
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                  <h4 style={{ margin: 0 }}>Detailed Audit Findings (FTD Benford 10–99 &amp; Co-Occurrence Graph)</h4>
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                    <input
                      type="text"
                      placeholder="Search doc / keyword..."
                      value={searchQuery}
                      onChange={(e) => {
                        setSearchQuery(e.target.value);
                        setFindingsPage(1);
                      }}
                      style={{ padding: "4px 8px", borderRadius: "6px", border: "1px solid var(--border-color)", fontSize: "0.8rem" }}
                    />
                    <select
                      value={severityFilter}
                      onChange={(e) => {
                        setSeverityFilter(e.target.value);
                        setFindingsPage(1);
                      }}
                      style={{ padding: "4px 8px", borderRadius: "6px", border: "1px solid var(--border-color)", fontSize: "0.8rem" }}
                    >
                      <option value="ALL">All Severities</option>
                      <option value="CRITICAL">CRITICAL</option>
                      <option value="HIGH">HIGH</option>
                      <option value="MEDIUM">MEDIUM</option>
                      <option value="LOW">LOW</option>
                    </select>
                  </div>
                </div>
              {(() => {
                const q = searchQuery.trim().toLowerCase();
                const filtered = jetReport.findings.filter((f) => {
                  if (severityFilter !== "ALL" && f.severity !== severityFilter) return false;
                  if (q && !`${f.target_id} ${f.rule_id} ${f.summary}`.toLowerCase().includes(q)) return false;
                  return true;
                });
                const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
                const safePage = Math.min(findingsPage, totalPages);
                const pageItems = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);
                return (
                  <>
                    {pageItems.map((f, idx) => (
                      <div
                        key={`${f.rule_id}-${idx}`}
                        style={{
                          padding: "12px 14px",
                          borderRadius: "8px",
                          border: "1px solid var(--border-color)",
                          display: "flex",
                          flexDirection: "column",
                          gap: "4px",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                          <SeverityBadge level={f.severity} />
                          <strong>{f.target_id}</strong>
                          <span style={{ fontSize: "0.8rem", opacity: 0.7 }}>{f.compliance_ref}</span>
                        </div>
                        <div style={{ fontSize: "0.92rem" }}>{f.summary}</div>
                        {engineerMode && (
                          <pre
                            style={{
                              margin: "6px 0 0",
                              padding: "8px",
                              borderRadius: "6px",
                              background: "rgba(15, 23, 42, 0.06)",
                              fontSize: "0.75rem",
                              overflowX: "auto",
                            }}
                          >
                            {JSON.stringify({ rule_id: f.rule_id, details: f.details }, null, 2)}
                          </pre>
                        )}
                      </div>
                    ))}
                    {totalPages > 1 && (
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.82rem", paddingTop: "6px" }}>
                        <span>
                          Showing {(safePage - 1) * PAGE_SIZE + 1}–{Math.min(safePage * PAGE_SIZE, filtered.length)} of {filtered.length} findings
                        </span>
                        <div style={{ display: "flex", gap: "6px" }}>
                          <button
                            className="btn btn-secondary"
                            style={{ padding: "3px 10px", fontSize: "0.78rem" }}
                            disabled={safePage <= 1}
                            onClick={() => setFindingsPage(safePage - 1)}
                          >
                            Prev
                          </button>
                          <span style={{ padding: "4px 6px" }}>Page {safePage} / {totalPages}</span>
                          <button
                            className="btn btn-secondary"
                            style={{ padding: "3px 10px", fontSize: "0.78rem" }}
                            disabled={safePage >= totalPages}
                            onClick={() => setFindingsPage(safePage + 1)}
                          >
                            Next
                          </button>
                        </div>
                      </div>
                    )}
                  </>
                );
              })()}
              </div>
              {engineerMode && (
                <div style={{ fontSize: "0.78rem", opacity: 0.75, marginTop: "6px" }}>
                  Input CSV SHA-256: <code>{jetReport.input_sha256}</code>
                </div>
              )}
            </div>
          )}

          {subTab === "sampling" && samplingReport && (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <div>
                <h4 style={{ margin: "0 0 8px" }}>Value Stratification</h4>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.88rem" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                      <th style={{ padding: "6px" }}>Value Band</th>
                      <th style={{ padding: "6px" }}>Count</th>
                      <th style={{ padding: "6px" }}>Total Value</th>
                      <th style={{ padding: "6px" }}>Share (%)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {samplingReport.strata.map((s) => (
                      <tr key={s.label} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px" }}>{s.label}</td>
                        <td style={{ padding: "6px" }}>{s.count}</td>
                        <td style={{ padding: "6px" }}>€{s.total_value.toLocaleString()}</td>
                        <td style={{ padding: "6px" }}>{s.pct_of_value}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div>
                <h4 style={{ margin: "0 0 8px" }}>
                  Selected MUS Sample (Interval: €{samplingReport.mus_sample.sampling_interval.toLocaleString()})
                </h4>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.88rem" }}>
                  <thead>
                    <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                      <th style={{ padding: "6px" }}>Document</th>
                      <th style={{ padding: "6px" }}>Amount</th>
                      <th style={{ padding: "6px" }}>Vendor / Account</th>
                      <th style={{ padding: "6px" }}>Posted By</th>
                      <th style={{ padding: "6px" }}>ISA 500 Vouch</th>
                    </tr>
                  </thead>
                  <tbody>
                    {samplingReport.mus_sample.selected_docs.map((d) => (
                      <tr key={d.doc_number} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px", fontWeight: 600 }}>{d.doc_number}</td>
                        <td style={{ padding: "6px" }}>€{d.amount.toLocaleString()}</td>
                        <td style={{ padding: "6px" }}>{d.vendor_or_account}</td>
                        <td style={{ padding: "6px" }}>{d.user_id}</td>
                        <td style={{ padding: "6px" }}>
                          <button
                            className="btn btn-secondary"
                            style={{ padding: "3px 8px", fontSize: "0.75rem" }}
                            onClick={() => {
                              setVouchDocNo(d.doc_number);
                              setVouchAmount(String(d.amount));
                              setSubTab("vouching");
                            }}
                          >
                            Vouch Doc
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {subTab === "vouching" && (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <div>
                <h4 style={{ margin: "0 0 6px" }}>Local Zero-LLM OCR Document Vouching (ISA 500)</h4>
                <p style={{ margin: "0 0 12px", fontSize: "0.84rem", opacity: 0.78 }}>
                  Upload a supporting invoice image (<code>.png</code>, <code>.jpg</code>), <code>.pdf</code>, or <code>.txt</code> to verify Amount, IBAN, and Cut-off Date against booked GL / MUS records.
                </p>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "10px", marginBottom: "10px" }}>
                  <label style={{ fontSize: "0.8rem" }}>
                    Expected Doc No:
                    <input
                      value={vouchDocNo}
                      onChange={(e) => setVouchDocNo(e.target.value)}
                      style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                    />
                  </label>
                  <label style={{ fontSize: "0.8rem" }}>
                    Expected Amount (€):
                    <input
                      type="number"
                      value={vouchAmount}
                      onChange={(e) => setVouchAmount(e.target.value)}
                      style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                    />
                  </label>
                  <label style={{ fontSize: "0.8rem" }}>
                    Expected Date:
                    <input
                      type="date"
                      value={vouchDate}
                      onChange={(e) => setVouchDate(e.target.value)}
                      style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                    />
                  </label>
                  <label style={{ fontSize: "0.8rem" }}>
                    Expected IBAN:
                    <input
                      value={vouchIban}
                      onChange={(e) => setVouchIban(e.target.value)}
                      style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                    />
                  </label>
                </div>
                <div style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg,.pdf,.txt"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) {
                        runVouching({
                          file,
                          expectedDocNumber: vouchDocNo,
                          expectedAmount: vouchAmount,
                          expectedDate: vouchDate,
                          expectedIban: vouchIban,
                        });
                      }
                    }}
                    style={{ fontSize: "0.82rem" }}
                  />
                  <button
                    className="btn btn-primary"
                    disabled={loading}
                    onClick={() =>
                      runVouching({
                        expectedDocNumber: vouchDocNo,
                        expectedAmount: vouchAmount,
                        expectedDate: vouchDate,
                        expectedIban: vouchIban,
                        ocrTextOverride: `COMMERCIAL INVOICE\nInvoice No: ${vouchDocNo}\nInvoice Date: 03/01/2027\nPay to IBAN: CY17002001280000001200527600\nGrand Total: EUR ${(Number(vouchAmount) * 0.89).toFixed(2)}\n`,
                      })
                    }
                  >
                    {loading ? "Vouching..." : "Run Sample Tampered Invoice Vouch"}
                  </button>
                </div>

                {/* Batch Auto-Matching Bar (DataSnipper-Style) */}
                <div style={{ marginTop: "12px", paddingTop: "12px", borderTop: "1px solid var(--border-color)", display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "0.84rem" }}>Batch MUS Auto-Vouching:</strong>
                  <input
                    type="file"
                    multiple
                    accept=".png,.jpg,.jpeg,.pdf,.txt"
                    onChange={(e) => runBatchVouching(e.target.files)}
                    style={{ fontSize: "0.8rem" }}
                  />
                  <button className="btn btn-secondary" disabled={loading} onClick={runSampleBatchVouching}>
                    {loading ? "Matching..." : "Run Sample Batch Vouch (3 MUS Docs)"}
                  </button>
                </div>
              </div>

              {/* Batch Summary Table */}
              {batchVouchingReport && (
                <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px", flexWrap: "wrap", gap: "8px" }}>
                    <h4 style={{ margin: 0 }}>Batch MUS Vouching Results (Click any row to inspect Visual Snips)</h4>
                    <span style={{ fontSize: "0.82rem" }}>
                      Matched: <strong style={{ color: "#059669" }}>{batchVouchingReport.matched_count}</strong> ·
                      Mismatch: <strong style={{ color: "#dc2626" }}>{batchVouchingReport.mismatch_count}</strong> ·
                      Missing: <strong style={{ color: "#d97706" }}>{batchVouchingReport.missing_support_count}</strong>
                    </span>
                  </div>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.84rem" }}>
                    <thead>
                      <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                        <th style={{ padding: "6px" }}>MUS Doc</th>
                        <th style={{ padding: "6px" }}>Matched File</th>
                        <th style={{ padding: "6px" }}>Extracted Total</th>
                        <th style={{ padding: "6px" }}>Snips</th>
                        <th style={{ padding: "6px" }}>Verdict</th>
                      </tr>
                    </thead>
                    <tbody>
                      {batchVouchingReport.results.map((r, i) => (
                        <tr
                          key={`${r.expected_doc_number}-${i}`}
                          onClick={() => setVouchingReport(r)}
                          style={{
                            borderBottom: "1px solid var(--border-color)",
                            cursor: "pointer",
                            backgroundColor: vouchingReport?.expected_doc_number === r.expected_doc_number ? "rgba(59, 130, 246, 0.12)" : "transparent",
                          }}
                        >
                          <td style={{ padding: "6px", fontWeight: 600 }}>{r.expected_doc_number}</td>
                          <td style={{ padding: "6px" }}>{r.filename}</td>
                          <td style={{ padding: "6px" }}>
                            {r.extracted.total_amount !== null ? `€${r.extracted.total_amount.toLocaleString()}` : "—"}
                          </td>
                          <td style={{ padding: "6px" }}>{r.snips?.length || 0} boxes</td>
                          <td style={{ padding: "6px" }}><SeverityBadge level={r.verdict} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {vouchingReport && (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "14px" }}>
                  {/* Left: Visual Bounding-Box Snipping Canvas */}
                  <div style={{ padding: "14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
                      <strong style={{ fontSize: "0.86rem" }}>Visual Snipping Overlay (Bounding Boxes)</strong>
                      {vouchingReport.low_confidence_warning && (
                        <SeverityBadge level="WARNING" label="Low OCR Confidence (<85%)" />
                      )}
                    </div>
                    <div
                      style={{
                        position: "relative",
                        width: "100%",
                        minHeight: "230px",
                        borderRadius: "6px",
                        border: "1px dashed var(--border-color)",
                        backgroundColor: "rgba(15, 23, 42, 0.35)",
                        overflow: "hidden",
                      }}
                    >
                      {vouchPreviewUrl ? (
                        <img src={vouchPreviewUrl} alt="Uploaded Invoice" style={{ width: "100%", display: "block" }} />
                      ) : (
                        <pre style={{ margin: 0, padding: "14px", fontSize: "0.78rem", opacity: 0.45, whiteSpace: "pre-wrap" }}>
                          {vouchingReport.extracted.raw_text_preview || "No document preview available."}
                        </pre>
                      )}
                      {(vouchingReport.snips || []).map((s, idx) => {
                        const isErr = s.status === "MISMATCH";
                        const [x, y, w, h] = s.bbox;
                        return (
                          <div
                            key={`${s.field_name}-${idx}`}
                            title={`${s.field_name}: ${s.value} (${Math.round(s.confidence * 100)}% OCR conf)`}
                            style={{
                              position: "absolute",
                              left: `${x * 100}%`,
                              top: `${y * 100}%`,
                              width: `${Math.max(w * 100, 22)}%`,
                              minHeight: `${Math.max(h * 100, 9)}%`,
                              border: `2px solid ${isErr ? "#ef4444" : "#10b981"}`,
                              backgroundColor: isErr ? "rgba(239, 68, 68, 0.22)" : "rgba(16, 185, 129, 0.20)",
                              borderRadius: "4px",
                              padding: "1px 5px",
                              fontSize: "0.68rem",
                              fontWeight: 700,
                              color: isErr ? "#fecaca" : "#d1fae5",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "space-between",
                              pointerEvents: "none",
                            }}
                          >
                            <span>{s.field_name}: {s.value}</span>
                            <span style={{ opacity: 0.85 }}>{Math.round(s.confidence * 100)}%</span>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Right: Vouching Verdict & Mismatches */}
                  <div style={{ padding: "14px", borderRadius: "8px", border: "1px solid var(--border-color)", display: "flex", flexDirection: "column", gap: "10px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                      <SeverityBadge level={vouchingReport.verdict} />
                      <strong>{vouchingReport.expected_doc_number}</strong>
                      <span style={{ fontSize: "0.82rem", opacity: 0.75 }}>
                        File: {vouchingReport.filename} ({vouchingReport.ocr_engine})
                      </span>
                    </div>
                    <div style={{ fontSize: "0.84rem", opacity: 0.85 }}>
                      Extracted: Amount <strong>{vouchingReport.extracted.total_amount !== null ? `€${vouchingReport.extracted.total_amount.toLocaleString()}` : "N/A"}</strong> ·
                      Date <strong>{vouchingReport.extracted.invoice_date || "N/A"}</strong> ·
                      IBAN <strong>{vouchingReport.extracted.iban || "N/A"}</strong>
                    </div>
                    {vouchingReport.mismatches.length === 0 ? (
                      <div style={{ color: "#059669", fontSize: "0.9rem", fontWeight: 600 }}>
                        All extracted invoice fields match the booked General Ledger record.
                      </div>
                    ) : (
                      vouchingReport.mismatches.map((m, idx) => (
                        <div key={`${m.rule_id}-${idx}`} style={{ padding: "10px 12px", borderRadius: "6px", border: "1px solid rgba(239, 68, 68, 0.35)" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                            <SeverityBadge level={m.severity} />
                            <strong>{m.rule_id}</strong>
                            <span style={{ fontSize: "0.78rem", opacity: 0.8 }}>Assertion: {m.assertion}</span>
                            <span style={{ fontSize: "0.78rem", opacity: 0.7 }}>{m.compliance_ref}</span>
                          </div>
                          <div style={{ marginTop: "4px", fontSize: "0.88rem" }}>{m.summary}</div>
                        </div>
                      ))
                    )}
                    {engineerMode && (
                      <div style={{ fontSize: "0.76rem", opacity: 0.75 }}>
                        Evidence SHA-256: <code>{vouchingReport.file_sha256}</code>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {subTab === "sod" && sodReport && (
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {sodReport.findings.map((f, idx) => (
                <div
                  key={`${f.target_id}-${idx}`}
                  style={{
                    padding: "12px 14px",
                    borderRadius: "8px",
                    border: "1px solid var(--border-color)",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <SeverityBadge level={f.severity} />
                    <strong>{f.target_id}</strong>
                    <span style={{ fontSize: "0.8rem", opacity: 0.7 }}>{f.compliance_ref}</span>
                  </div>
                  <div style={{ marginTop: "4px", fontSize: "0.92rem" }}>{f.summary}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
