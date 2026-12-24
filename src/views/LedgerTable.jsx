import React from "react";

/** Newest entry first. */
export function LedgerTable({ entries }) {
  return (
    <div className="table-scroll">
      <table className="audit-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Time</th>
            <th>Actor</th>
            <th>Action</th>
            <th>Details</th>
            <th>Entry hash</th>
          </tr>
        </thead>
        <tbody>
          {[...entries].reverse().map((entry) => (
            <tr key={entry.seq_id}>
              <td className="mono">{entry.seq_id}</td>
              <td>{new Date(entry.timestamp).toLocaleString()}</td>
              <td><strong>{entry.actor_name}</strong></td>
              <td>
                <span className={entry.action.startsWith("BLOCKED_") ? "badge-blocked" : "badge-disbursed"}>
                  {entry.action}
                </span>
              </td>
              <td>{entry.details}</td>
              <td className="mono" title={entry.entry_hash}>{entry.entry_hash.replace("v2:", "").slice(0, 12)}…</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
