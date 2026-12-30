import React from "react";
import { AuditPage } from "./AuditPage.jsx";
import { SeverityBadge } from "./SeverityBadge.jsx";

export function VouchingPage({ audit }) {
  const {
    loading,
    vouchingReport,
    setVouchingReport,
    vouchPreviewUrl,
    vouchForm,
    setVouchForm,
    batchVouchingReport,
    runVouching,
    runBatchVouching,
    runSampleBatchVouching,
  } = audit.scanner;
  const { engineerMode } = audit;

  return (
    <AuditPage
      title="Invoice vouching"
      description="Compares invoices with the booked amount, IBAN and date. Runs locally (ISA 500)."
      audit={audit}
      showResults={true}
      emptyText=""
    >
      {() => (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "10px", marginBottom: "10px" }}>
              <label style={{ fontSize: "0.8rem" }}>
                Expected Doc No:
                <input
                  value={vouchForm.docNumber}
                  onChange={(e) => setVouchForm((form) => ({ ...form, docNumber: e.target.value }))}
                  style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label style={{ fontSize: "0.8rem" }}>
                Expected Amount (€):
                <input
                  type="number"
                  value={vouchForm.amount}
                  onChange={(e) => setVouchForm((form) => ({ ...form, amount: e.target.value }))}
                  style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label style={{ fontSize: "0.8rem" }}>
                Expected Date:
                <input
                  type="date"
                  value={vouchForm.date}
                  onChange={(e) => setVouchForm((form) => ({ ...form, date: e.target.value }))}
                  style={{ width: "100%", marginTop: "4px", padding: "5px 8px", borderRadius: "6px", border: "1px solid var(--border-color)" }}
                />
              </label>
              <label style={{ fontSize: "0.8rem" }}>
                Expected IBAN:
                <input
                  value={vouchForm.iban}
                  onChange={(e) => setVouchForm((form) => ({ ...form, iban: e.target.value }))}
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
                      expectedDocNumber: vouchForm.docNumber,
                      expectedAmount: vouchForm.amount,
                      expectedDate: vouchForm.date,
                      expectedIban: vouchForm.iban,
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
                    expectedDocNumber: vouchForm.docNumber,
                    expectedAmount: vouchForm.amount,
                    expectedDate: vouchForm.date,
                    expectedIban: vouchForm.iban,
                    ocrTextOverride: `COMMERCIAL INVOICE\nInvoice No: ${vouchForm.docNumber}\nInvoice Date: 03/01/2027\nPay to IBAN: CY17002001280000001200527600\nGrand Total: EUR ${(Number(vouchForm.amount) * 0.89).toFixed(2)}\n`,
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
                  Matched: <strong style={{ color: "var(--emerald-accent)" }}>{batchVouchingReport.matched_count}</strong> ·
                  Mismatch: <strong style={{ color: "var(--rose-text)" }}>{batchVouchingReport.mismatch_count}</strong> ·
                  Missing: <strong style={{ color: "var(--amber-accent)" }}>{batchVouchingReport.missing_support_count}</strong>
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
                      <td style={{ padding: "6px", fontWeight: 600 }}>
                        {/* Keyboard access: the click bubbles to the row's handler */}
                        <button type="button" className="link-button" aria-pressed={vouchingReport?.expected_doc_number === r.expected_doc_number}>{r.expected_doc_number}</button>
                      </td>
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
                {vouchingReport.ocr_engine !== "local-rapidocr-onnx" && (
                  <p className="section-note">Box positions are approximate: this reader returns text without coordinates.</p>
                )}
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
                  <div style={{ color: "var(--emerald-accent)", fontSize: "0.9rem", fontWeight: 600 }}>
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
    </AuditPage>
  );
}
