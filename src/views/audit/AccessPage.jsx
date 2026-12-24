import React from "react";
import { SAMPLE_SAP_SOD_CSV } from "../../controllers/useAuditScanner.js";
import { AuditPage } from "./AuditPage.jsx";
import { SeverityBadge } from "./SeverityBadge.jsx";

export function AccessPage({ audit }) {
  const {
    loading,
    sodReport,
    runSodScan,
    handleFileUpload,
  } = audit.scanner;

  return (
    <AuditPage
      title="User access conflicts"
      description="Finds SAP users holding permissions that should be separated, such as creating vendors and paying them."
      audit={audit}
      showResults={Boolean(sodReport)}
      emptyText="Upload a user-role extract or run the sample."
      input={
        <>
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
              runSodScan(SAMPLE_SAP_SOD_CSV);
            }}
          >
            {loading ? "Scanning..." : "Run Sample SAP SoD Scan"}
          </button>
        </>
      }
    >
      {() => (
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
    </AuditPage>
  );
}
