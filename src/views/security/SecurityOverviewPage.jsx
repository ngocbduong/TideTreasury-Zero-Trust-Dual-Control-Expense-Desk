import React from "react";
import { LockIcon } from "../../icons.jsx";
import { LedgerTable } from "../LedgerTable.jsx";
import { PageHeader } from "../PageHeader.jsx";
import { SigningKeys } from "./SigningKeys.jsx";

function StatusTile({ label, value, tone, note }) {
  return (
    <div className="metric-card">
      <div className="metric-header">{label}</div>
      <div className={`metric-value tone-${tone}`}>{value}</div>
      <div className="metric-subtext">{note}</div>
    </div>
  );
}

export function SecurityOverviewPage({ health, ledger, currentActor, canRevoke, notify }) {
  const blocked = ledger?.filter((entry) => entry.action.startsWith("BLOCKED_"));
  const tide = health?.auth_mode === "tidecloak";
  const signingUp = health?.signature_check === "CLOSED";

  return (
    <>
      <PageHeader
        title="Security overview"
        description="The controls that protect payments, and the attempts they have stopped."
      />

      <div className="metrics-grid">
        <StatusTile
          label="Audit trail integrity"
          value={!health ? "—" : health.ledger_valid ? "Intact" : "Broken"}
          tone={!health ? "neutral" : health.ledger_valid ? "good" : "bad"}
          note={health ? `${health.ledger_entries} chained entries checked` : "Backend not reachable"}
        />
        <StatusTile
          label="Signature check"
          value={!health ? "—" : signingUp ? "Available" : "Halted"}
          tone={!health ? "neutral" : signingUp ? "good" : "bad"}
          note="ECDSA P-384 and ML-DSA-65. If it fails, payments stop instead of passing unsigned"
        />
        <StatusTile
          label="Refused signatures"
          value={blocked ? blocked.length : "—"}
          tone={blocked?.length ? "bad" : "neutral"}
          note={blocked ? "Recorded in the audit trail" : "Visible to the committee only"}
        />
        <StatusTile
          label="Sign-in"
          value={!health ? "—" : tide ? "TideCloak" : "Demo"}
          tone={!health ? "neutral" : tide ? "good" : "warn"}
          note={tide ? "Every request needs a token and proof of its key" : "Identity switcher with test tokens, not real sign-in"}
        />
      </div>

      <section className="card page-section">
        <h3>Who must sign</h3>
        <p className="section-note">
          Checked by the server on every signature. Requesters cannot approve their own payment, and system
          administrators cannot sign. Other currencies are converted to USD first.
        </p>
        <div className="table-scroll">
          <table className="doa-table">
            <thead>
              <tr>
                <th>Authority Tier</th>
                <th>Threshold Limit</th>
                <th>Quorum Model</th>
                <th>Authorized Approvers</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><span className="badge-doa-t1">Tier 1 (Minor)</span></td>
                <td>Under $5,000</td>
                <td><strong>1 Key</strong> (Single Sign)</td>
                <td>Any committee member</td>
              </tr>
              <tr>
                <td><span className="badge-doa-t2">Tier 2 (Standard)</span></td>
                <td>$5,000 – $100,000</td>
                <td><strong>2 of 4 Keys</strong> (Dual-Control)</td>
                <td>CFO + CCO or Lead Auditor</td>
              </tr>
              <tr>
                <td><span className="badge-doa-t3">Tier 3 (VIP / M&amp;A)</span></td>
                <td>Over $100,000 or VIP Mandate</td>
                <td><strong>3 of 4 Keys</strong> (Super-Quorum)</td>
                <td>CFO + CCO or Lead Auditor + CEO</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <SigningKeys currentActor={currentActor} canRevoke={canRevoke} notify={notify} />

      <section className="card page-section">
        <h3>Refused signatures</h3>
        {!blocked && (
          <p className="section-note"><LockIcon className="w-4 h-4" /> Switch to a committee member to see the attempts.</p>
        )}
        {blocked?.length === 0 && <p className="section-note">None so far. Use Attack tests to try the controls.</p>}
        {blocked?.length > 0 && <LedgerTable entries={blocked} />}
      </section>
    </>
  );
}
