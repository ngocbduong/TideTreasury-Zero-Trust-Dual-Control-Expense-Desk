import React from "react";
import { SAMPLE_SAP_JOURNAL_CSV } from "../../controllers/useAuditScanner.js";

/** One upload feeds both the anomaly and the sampling page. */
export function LedgerInput({ scanner }) {
  const { loading, sampleSize, setSampleSize, runJournalSuite, handleFileUpload } = scanner;
  return (
    <>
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
          runJournalSuite(SAMPLE_SAP_JOURNAL_CSV);
        }}
      >
        {loading ? "Scanning..." : "Run Sample SAP Ledger Audit"}
      </button>
    </>
  );
}
