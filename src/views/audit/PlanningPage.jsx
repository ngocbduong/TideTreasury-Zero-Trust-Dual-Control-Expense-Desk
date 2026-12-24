import React from "react";
import { SAMPLE_TRIAL_BALANCE_CSV } from "../../controllers/useAuditScanner.js";
import { AuditPage } from "./AuditPage.jsx";
import { SeverityBadge } from "./SeverityBadge.jsx";

export function PlanningPage({ audit }) {
  const {
    loading,
    planningReport,
    benchmark,
    setBenchmark,
    pctThreshold,
    setPctThreshold,
    runPlanningReview,
    handleFileUpload,
  } = audit.scanner;
  const { engineerMode } = audit;

  return (
    <AuditPage
      title="Planning and materiality"
      description="Checks the trial balance, sets materiality and recommends which audit cycles to test."
      audit={audit}
      showResults={Boolean(planningReport)}
      emptyText="Upload a trial balance or run the sample to see materiality, ratios and scoping."
      input={
        <>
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
                handleFileUpload(e.target.files?.[0], "planning");
              }}
              style={{ fontSize: "0.82rem" }}
            />
          </div>
          <button
            className="btn btn-primary"
            disabled={loading}
            onClick={() => {
              runPlanningReview(SAMPLE_TRIAL_BALANCE_CSV);
            }}
          >
            {loading ? "Analyzing..." : "Run Sample Trial Balance Review"}
          </button>
        </>
      }
    >
      {() => (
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
              <div style={{ fontSize: "1.2rem", fontWeight: 700, marginTop: "4px", color: "var(--blue-text)" }}>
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
                      ? "var(--emerald-accent)"
                      : "var(--rose-text)",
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
                    <td style={{ padding: "6px", fontWeight: 600, color: r.flagged ? "var(--amber-accent)" : "var(--emerald-accent)" }}>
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
    </AuditPage>
  );
}
