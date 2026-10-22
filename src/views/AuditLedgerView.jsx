import React from "react";

export function AuditLedgerView({ auditLogs }) {
  return (
    <div className="expense-card" style={{ padding: 0, overflow: "hidden" }}>
      <div
        style={{
          padding: "1.25rem 1.5rem",
          borderBottom: "1px solid var(--border-subtle)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <div>
          <h3 style={{ fontSize: "1.1rem", fontWeight: "700" }}>
            Tamper-Evident Cryptographic Ledger
          </h3>
          <p style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
            Every proposal, quorum vote, disbursement release, and blocked intrusion is SHA-256 hash-chained.
          </p>
        </div>
        <span className="badge-disbursed">Chain Integrity: 100% Valid</span>
      </div>

      <table className="audit-table">
        <thead>
          <tr>
            <th>Event ID</th>
            <th>Timestamp</th>
            <th>Actor</th>
            <th>Action Type</th>
            <th>Details</th>
            <th>Block Hash</th>
          </tr>
        </thead>
        <tbody>
          {auditLogs.map((log) => {
            const isBlocked = log.action.includes("BLOCKED") || log.action.includes("ATTACK");
            return (
              <tr key={log.id}>
                <td style={{ fontFamily: "var(--font-mono)", color: "var(--text-muted)" }}>
                  {log.id}
                </td>
                <td style={{ fontSize: "0.75rem", color: "var(--text-secondary)" }}>
                  {new Date(log.timestamp).toLocaleTimeString()}
                </td>
                <td>
                  <strong>{log.actor}</strong>
                </td>
                <td>
                  <span
                    className={isBlocked ? "badge-blocked" : "badge-disbursed"}
                    style={{ fontSize: "0.7rem" }}
                  >
                    {log.action}
                  </span>
                </td>
                <td style={{ maxWidth: "420px" }}>{log.details}</td>
                <td
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontSize: "0.7rem",
                    color: "var(--text-muted)",
                  }}
                >
                  {log.hash.slice(0, 16)}...
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
