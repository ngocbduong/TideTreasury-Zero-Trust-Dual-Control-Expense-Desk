import React from "react";
import { LockIcon } from "../../icons.jsx";
import { LedgerTable } from "../LedgerTable.jsx";
import { PageHeader } from "../PageHeader.jsx";

export function AuditTrailPage({ entries, integrity, onExport }) {
  return (
    <>
      <PageHeader
        title="Audit trail"
        description="Every request, signature, release, refusal and audit run, hash-chained on the server."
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
          {integrity && (
            <span className={integrity.valid ? "badge-disbursed" : "badge-blocked"}>
              {integrity.valid ? `Chain verified · ${integrity.total_entries} entries` : `Chain broken: ${integrity.reason}`}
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
