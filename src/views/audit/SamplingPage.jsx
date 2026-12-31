import React from "react";
import { LedgerInput } from "./LedgerInput.jsx";
import { AuditPage } from "./AuditPage.jsx";

export function SamplingPage({ audit, onNavigate }) {
  const {
    samplingReport,
    setVouchForm,
  } = audit.scanner;

  return (
    <AuditPage
      title="Sampling"
      description="Selects documents by monetary unit sampling (ISA 530) for you to check against invoices."
      audit={audit}
      showResults={Boolean(samplingReport)}
      emptyText="Upload a journal extract or run the sample to draw a sample."
      input={<LedgerInput scanner={audit.scanner} />}
    >
      {() => (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <div>
            <h4 style={{ margin: "0 0 8px" }}>
              Value Stratification (Book value: €{samplingReport.total_book_value.toLocaleString()})
            </h4>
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
                          setVouchForm((form) => ({
                            ...form,
                            docNumber: d.doc_number,
                            amount: String(d.amount),
                            date: d.posting_date.slice(0, 10),
                            iban: d.iban,
                          }));
                          onNavigate("audit_vouching");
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
    </AuditPage>
  );
}
