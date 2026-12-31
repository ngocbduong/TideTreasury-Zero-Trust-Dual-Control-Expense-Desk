import React, { useEffect, useState } from "react";
import { LockIcon } from "../../icons.jsx";
import { verifyLedger } from "../../services/auditLog.js";
import { treasuryApi } from "../../services/treasuryApi.js";
import { LedgerTable } from "../LedgerTable.jsx";
import { PageHeader } from "../PageHeader.jsx";

export function AuditTrailPage({ actorId, entries, integrity, onExport }) {
  const [own, setOwn] = useState(null);

  // The server's verdict alone would prove little, so this browser recomputes every hash
  useEffect(() => {
    if (!entries) return undefined;
    let current = true;
    setOwn(null);
    treasuryApi
      .listLedgerPayloads(actorId)
      .then((payloads) => verifyLedger(entries, payloads))
      .catch((err) => ({ valid: false, reason: err.message }))
      .then((result) => current && setOwn(result));
    return () => {
      current = false;
    };
  }, [actorId, entries]);

  return (
    <>
      <PageHeader
        title="Audit trail"
        description="Every request, signature, release, refusal and audit run, linked by SHA-256 hashes and recomputed in this browser."
      >
        {entries && (
          <>
            <button className="btn btn-secondary" onClick={() => onExport("csv")}>Export CSV</button>
            <button className="btn btn-primary" onClick={() => onExport("json")}>Export evidence pack</button>
          </>
        )}
      </PageHeader>
      {entries ? (
        <section className="card page-section">
          <span className={own?.valid === false ? "badge-blocked" : "badge-disbursed"}>
            {!own ? "Recomputing hashes..." : own.valid ? `Recomputed in this browser · ${own.total} entries match` : `This browser found a problem: ${own.reason}`}
          </span>{" "}
          {integrity && (
            <span className={integrity.valid ? "badge-disbursed" : "badge-blocked"}>
              {integrity.valid ? `Server check · chain intact · ${integrity.total_entries} entries` : `Server check · chain broken: ${integrity.reason}`}
            </span>
          )}
          <LedgerTable entries={entries} />
        </section>
      ) : (
        <div className="notice-amber">
          <LockIcon className="w-4 h-4" />
          <span>The audit trail is only visible to committee members. Switch identity to read it.</span>
        </div>
      )}
    </>
  );
}
