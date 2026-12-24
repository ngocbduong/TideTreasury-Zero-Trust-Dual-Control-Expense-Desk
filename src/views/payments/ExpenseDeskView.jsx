import React from "react";
import { CheckCircleIcon, KeyIcon, LockIcon, ShieldAlertIcon, ShieldCheckIcon } from "../../icons.jsx";
import { formatMoney, seatLabel, tierFor } from "./approvalLabels.js";

export function ExpenseDeskView({ expenses, currentActor, loading, busy, onSignExpense, onLoadDemo }) {
  return (
    <div className="expense-list">
      {expenses.length === 0 && !loading && (
        <div className="expense-card empty-state">
          <h3>No payment requests yet</h3>
          <p>Create one with New request, or submit six sample requests as Alice and James.</p>
          <button className="btn btn-primary" onClick={onLoadDemo} disabled={busy}>
            {busy ? "Submitting..." : "Submit sample requests"}
          </button>
        </div>
      )}

      {expenses.map((expense) => (
        <ExpenseCard
          key={expense.id}
          expense={expense}
          currentActor={currentActor}
          disabled={busy || loading}
          onSign={() => onSignExpense(expense)}
        />
      ))}
    </div>
  );
}

const STATUS_BADGES = {
  PENDING_REVIEW: { className: "badge-pending", label: "Awaiting signatures" },
  FLAGGED_FOR_COMPLIANCE: { className: "badge-blocked", label: "Flagged for compliance" },
  APPROVED_QUORUM: { className: "badge-disbursed", label: "Approved" },
  DISBURSED: { className: "badge-disbursed", label: "Disbursed" },
  REJECTED: { className: "badge-blocked", label: "Rejected" },
  BLOCKED: { className: "badge-blocked", label: "Blocked" },
};

const CLOSED_STATUSES = new Set(["DISBURSED", "REJECTED", "BLOCKED"]);

function ExpenseCard({ expense, currentActor, disabled, onSign }) {
  const { approval } = expense;
  const isClosed = CLOSED_STATUSES.has(expense.status);
  const tier = tierFor(approval.required_quorum);
  const badge = STATUS_BADGES[expense.status];

  return (
    <article className="expense-card">
      <div className="expense-header">
        <div className="expense-title-group">
          <div className="badge-row">
            <span className="expense-id-tag">
              {expense.id} · Submitted by {expense.requester_name} ({new Date(expense.created_at).toLocaleDateString()})
            </span>
            <span className={tier.badgeClass}>{tier.label}</span>
            {expense.priority === "EMERGENCY_VIP" && <span className="badge-blocked">VIP mandate</span>}
          </div>
          <h3 className="expense-payee">{expense.payee}</h3>
          <p className="expense-purpose">{expense.purpose}</p>
          <span className="expense-id-tag">
            Ref: {expense.invoice_ref} · Account: {expense.iban_or_account}
          </span>
        </div>

        <div className="expense-amount-group">
          <div className="expense-amount">{formatMoney(expense.amount, expense.currency)}</div>
          <span className="expense-category-pill">{expense.category}</span>
        </div>
      </div>

      {expense.priority === "EMERGENCY_VIP" && !isClosed && (
        <div className="notice-amber">
          <ShieldCheckIcon className="w-4 h-4" />
          <span>
            Verify this request through a second channel. A phone call or voice message from an executive
            is not an approval: CFO, CCO/Auditor and CEO must each sign.
          </span>
        </div>
      )}

      {expense.risk_flags.map((flag) => (
        <div key={flag.rule_id} className="notice-amber">
          <ShieldAlertIcon className="w-4 h-4" />
          <span><strong>{flag.severity}</strong> · {flag.message}</span>
        </div>
      ))}

      <div className="expense-quorum-section">
        <div className="quorum-status-row">
          <div className="quorum-status-label">
            <KeyIcon className="w-4 h-4" />
            <span>{expense.signatures.length} of {approval.required_quorum} signatures</span>
          </div>
          <span className={badge.className}>{badge.label}</span>
        </div>

        <div className="doa-stages-track">
          {approval.seats.map((seat) => {
            const isYours = approval.can_sign && seat.roles.includes(currentActor.role);
            const { name, who } = seatLabel(seat.roles);
            return (
              <div
                key={seat.roles.join()}
                className={`doa-stage-pill ${seat.signed_by ? "completed" : isYours ? "active" : "pending"}`}
              >
                <div className="doa-stage-top-row">
                  <span>{seat.signed_by && <CheckCircleIcon className="w-4 h-4" />} {name}</span>
                  <span className="stage-state">{seat.signed_by ? "Signed" : isYours ? "Your turn" : "Open"}</span>
                </div>
                <div className="doa-stage-role">{seat.signed_by || who}</div>
              </div>
            );
          })}
        </div>

        <details className="crypto-details">
          <summary>Cryptographic evidence</summary>
          <dl>
            <dt>Payment digest (SHA-256)</dt>
            <dd>{expense.digest_hash}</dd>
            {expense.signatures.map((sig) => (
              <React.Fragment key={sig.signer_id}>
                <dt>{sig.signer_name} · {sig.key_id}</dt>
                <dd>{sig.signature_hex}</dd>
              </React.Fragment>
            ))}
            {expense.release_token && (
              <>
                <dt>Release token</dt>
                <dd>{expense.release_token}</dd>
              </>
            )}
          </dl>
        </details>

        {!isClosed && (
          <div className="sign-row">
            <span className={approval.can_sign ? "sign-hint ready" : "sign-hint"}>
              {approval.can_sign ? (
                `You can sign as ${currentActor.role}. Signatures may be given in any order.`
              ) : (
                <><LockIcon className="w-4 h-4" /> {approval.reason}</>
              )}
            </span>
            <button className="btn btn-sign" disabled={disabled || !approval.can_sign} onClick={onSign}>
              <KeyIcon className="w-4 h-4" />
              {approval.code === "DUPLICATE_SIGNATURE" ? "Signed" : "Sign payment"}
            </button>
          </div>
        )}
      </div>
    </article>
  );
}
