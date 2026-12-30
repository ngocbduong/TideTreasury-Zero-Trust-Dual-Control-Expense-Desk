import React, { useState } from "react";
import { ALL_IFRS_CYCLES } from "../../controllers/useAuditScanner.js";
import { SAMPLE_CYCLE_TRANSACTIONS_CSV } from "../../models/auditSamples.js";
import { AuditPage } from "./AuditPage.jsx";
import { SeverityBadge } from "./SeverityBadge.jsx";

const ASSERTION_COLS = [
  "Existence/Occurrence",
  "Completeness",
  "Accuracy",
  "Cut-off",
  "Valuation",
  "Classification",
];

export function CyclesPage({ audit }) {
  const {
    loading,
    planningReport,
    cycleReport,
    selectedCycles,
    toggleCycle,
    selectAllCycles,
    clearCycles,
    syncHighRiskFromPlanning,
    fiscalYearEnd,
    setFiscalYearEnd,
    runCycleAudit,
    handleFileUpload,
  } = audit.scanner;
  const { engineerMode } = audit;
  const [selectedCycle, setSelectedCycle] = useState("ALL");

  return (
    <AuditPage
      title="Cycle testing"
      description="Tests the selected IFRS cycles against the audit assertions, using the materiality from Planning."
      audit={audit}
      showResults={Boolean(cycleReport)}
      emptyText="Choose cycles, then upload transactions or run the sample."
      input={
        <>
          <div style={{ display: "flex", gap: "6px", marginBottom: "8px", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={selectAllCycles}>
              Select All ({ALL_IFRS_CYCLES.length})
            </button>
            <button type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={clearCycles}>
              Clear
            </button>
            {planningReport && (
              <button type="button" className="btn btn-secondary" style={{ padding: "3px 8px", fontSize: "0.75rem" }} onClick={syncHighRiskFromPlanning}>
                Tick High-Risk from Planning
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
              runCycleAudit(SAMPLE_CYCLE_TRANSACTIONS_CSV);
            }}
          >
            {loading ? "Testing..." : `Run Audit on ${selectedCycles.length} Selected Cycle(s)`}
          </button>
        </>
      }
    >
      {() => (
        <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
          {/* Cycle Audit KPI Strip */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "10px" }}>
            <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Active PM / CTT Threshold</div>
              <div style={{ fontSize: "1.05rem", fontWeight: 700, marginTop: "4px", color: "var(--blue-text)" }}>
                €{cycleReport.performance_materiality.toLocaleString()} / €{cycleReport.clearly_trivial.toLocaleString()}
              </div>
            </div>
            <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Material Findings (&ge; PM)</div>
              <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "var(--rose-text)" }}>
                {cycleReport.material_findings_count} <span style={{ fontSize: "0.82rem", opacity: 0.8 }}>/ {cycleReport.findings_count} total</span>
              </div>
            </div>
            <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Critical Fraud / Cut-off Flags</div>
              <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "var(--amber-accent)" }}>
                {cycleReport.critical_count}
              </div>
            </div>
            <div style={{ padding: "12px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.76rem", opacity: 0.7 }}>Trivial Filtered (&lt; CTT)</div>
              <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "var(--emerald-accent)" }}>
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

          {/* 12x6 Audit Assertions Coverage Matrix */}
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
                    <td style={{ padding: "6px", fontWeight: 600 }}>
                      {/* Keyboard access: the click bubbles to the row's handler */}
                      <button type="button" className="link-button" aria-pressed={selectedCycle === m.audit_cycle}>{m.audit_cycle}</button>
                    </td>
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
    </AuditPage>
  );
}
