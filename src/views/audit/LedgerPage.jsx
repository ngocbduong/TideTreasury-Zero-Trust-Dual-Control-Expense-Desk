import React, { useState } from "react";
import { LedgerInput } from "./LedgerInput.jsx";
import { AuditPage } from "./AuditPage.jsx";
import { SeverityBadge } from "./SeverityBadge.jsx";

const PAGE_SIZE = 25;

export function LedgerPage({ audit }) {
  const {
    loading,
    activePM,
    activeCTT,
    jetReport,
    expectedPatterns,
    markAsExpectedPattern,
    removeExpectedPattern,
  } = audit.scanner;
  const { engineerMode } = audit;
  const [searchQuery, setSearchQuery] = useState("");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [findingsPage, setFindingsPage] = useState(1);

  return (
    <AuditPage
      title="Journal anomalies"
      description="Finds unusual postings in the general ledger: odd hours, split payouts, gaps, duplicates and Benford deviations."
      audit={audit}
      showResults={Boolean(jetReport)}
      emptyText="Upload a journal extract or run the sample to see anomalies."
      input={<LedgerInput scanner={audit.scanner} />}
    >
      {() => (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          {/* False Positive Reduction KPI Strip */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "10px" }}>
            <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Risk Triage Queue</div>
              <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "4px", color: "var(--rose-text)" }}>
                {jetReport.risk_triage?.length || 0} doc(s)
              </div>
            </div>
            <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Trivial Filtered (&lt; CTT)</div>
              <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "4px", color: "var(--emerald-accent)" }}>
                {jetReport.trivial_filtered_count || 0}
              </div>
            </div>
            <div style={{ padding: "10px 14px", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div style={{ fontSize: "0.75rem", opacity: 0.7 }}>Expected Patterns Suppressed</div>
              <div style={{ fontSize: "1.15rem", fontWeight: 700, marginTop: "4px", color: "var(--blue-text)" }}>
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
                        color: "var(--rose-text)",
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
                  aria-label="Search findings by document or keyword"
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
    </AuditPage>
  );
}
