// End-User-First Auditor Workspace (CFO / Internal & External Auditors)
// Pure presentation layer consuming headless `useAuditScanner` hook

import React, { useState } from "react";
import {
  useAuditScanner,
  SAMPLE_SAP_SOD_CSV,
  SAMPLE_SAP_JOURNAL_CSV,
} from "../controllers/useAuditScanner.js";

const SEVERITY_COLORS = {
  CRITICAL: { bg: "rgba(239, 68, 68, 0.14)", color: "#dc2626", border: "rgba(239, 68, 68, 0.4)" },
  HIGH: { bg: "rgba(245, 158, 11, 0.14)", color: "#d97706", border: "rgba(245, 158, 11, 0.4)" },
  MEDIUM: { bg: "rgba(59, 130, 246, 0.14)", color: "#2563eb", border: "rgba(59, 130, 246, 0.4)" },
  LOW: { bg: "rgba(16, 185, 129, 0.14)", color: "#059669", border: "rgba(16, 185, 129, 0.4)" },
};

function SeverityBadge({ level }) {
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
      {level}
    </span>
  );
}

export function AuditorWorkspaceView({ currentActorId, engineerMode }) {
  const {
    loading,
    error,
    sodReport,
    jetReport,
    samplingReport,
    ledgerIntegrity,
    sampleSize,
    setSampleSize,
    runSodScan,
    runJournalSuite,
    handleFileUpload,
    exportWorkpaper,
  } = useAuditScanner(currentActorId);

  const [subTab, setSubTab] = useState("journal");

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
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: "14px" }}>
        <div className="card" style={{ padding: "18px" }}>
          <h3 style={{ margin: "0 0 6px", fontSize: "1rem" }}>1. General Ledger &amp; Sampling (BKPF / BSEG)</h3>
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
              accept=".csv"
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
          <h3 style={{ margin: "0 0 6px", fontSize: "1rem" }}>2. User Access Conflicts (SAP USR02 / T-Codes)</h3>
          <p style={{ margin: "0 0 12px", fontSize: "0.85rem", opacity: 0.75 }}>
            Identifies employees holding conflicting SAP permissions (e.g. Vendor Creation + Payment Execution).
          </p>
          <div style={{ marginBottom: "10px" }}>
            <input
              type="file"
              accept=".csv"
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
            <div style={{ fontSize: "0.78rem", opacity: 0.7 }}>GoBD Evidence Integrity</div>
            <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "6px", color: ledgerIntegrity?.valid ? "#059669" : "#dc2626" }}>
              {ledgerIntegrity ? (ledgerIntegrity.valid ? "Verified (Immutable)" : "Tampered") : "—"}
            </div>
          </div>
        </div>
      )}

      {/* Results Sub-Tabs */}
      {(sodReport || jetReport || samplingReport) && (
        <div className="card" style={{ padding: "18px" }}>
          <div style={{ display: "flex", gap: "8px", marginBottom: "16px", flexWrap: "wrap" }}>
            <button className={`tab-btn ${subTab === "journal" ? "active" : ""}`} onClick={() => setSubTab("journal")}>
              Journal Anomalies ({jetReport?.findings_count || 0})
            </button>
            <button className={`tab-btn ${subTab === "sampling" ? "active" : ""}`} onClick={() => setSubTab("sampling")}>
              MUS Sample &amp; Stratification ({samplingReport?.mus_sample?.selected_count || 0})
            </button>
            <button className={`tab-btn ${subTab === "sod" ? "active" : ""}`} onClick={() => setSubTab("sod")}>
              SAP Access Conflicts ({sodReport?.findings_count || 0})
            </button>
          </div>

          {subTab === "journal" && jetReport && (
            <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
              {jetReport.findings.map((f, idx) => (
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
                    </tr>
                  </thead>
                  <tbody>
                    {samplingReport.mus_sample.selected_docs.map((d) => (
                      <tr key={d.doc_number} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px", fontWeight: 600 }}>{d.doc_number}</td>
                        <td style={{ padding: "6px" }}>€{d.amount.toLocaleString()}</td>
                        <td style={{ padding: "6px" }}>{d.vendor_or_account}</td>
                        <td style={{ padding: "6px" }}>{d.user_id}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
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
