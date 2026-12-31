import React from "react";
import { CheckCircleIcon, KeyIcon, ShieldAlertIcon, ShieldCheckIcon, XCircleIcon } from "../../icons.jsx";
import { readerLabel, formatMoney, pendingLabel, seatLabel, tierFor } from "./approvalLabels.js";
import { DecisionActions } from "./DecisionActions.jsx";
import { SignatureEvidence } from "./SignatureEvidence.jsx";

export function ExpenseDeskView({ expenses, committee, currentActor, loading, busy, onSignExpense, onRejectExpense, onLoadDemo, onOpenRoute }) {
  return (
    <div className="expense-list">
      {expenses.length === 0 && !loading && (
        <div className="expense-card empty-state">
          <h3>No payment requests yet</h3>
          <p>Create one with New request{onLoadDemo && ", or submit six sample requests as Alice and James"}.</p>
          {onLoadDemo && (
            <button className="btn btn-primary" onClick={onLoadDemo} disabled={busy}>
              {busy ? "Submitting..." : "Submit sample requests"}
            </button>
          )}
        </div>
      )}

      {expenses.map((expense) => (
        <ExpenseCard
          key={expense.id}
          expense={expense}
          committee={committee}
          currentActor={currentActor}
          onOpenRoute={() => onOpenRoute(expense.id)}
          disabled={busy || loading}
          onSign={onSignExpense}
          onReject={onRejectExpense}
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

function ExpenseCard({ expense, committee, currentActor, disabled, onOpenRoute, onSign, onReject }) {
  const { approval } = expense;
  const isClosed = CLOSED_STATUSES.has(expense.status);
  const tier = tierFor(approval.required_quorum);
  const badge = expense.log_problem ? { className: "badge-blocked", label: "Does not match the audit log" } : STATUS_BADGES[expense.status];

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
            {expense.prepared_by && <span className="badge-pending">{readerLabel(expense.prepared_by).badge}, checked by {expense.requester_name}</span>}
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

      {expense.log_problem && (
        <div className="result-box blocked" role="alert">
          <ShieldAlertIcon className="w-4 h-4" />
          <span>{expense.log_problem} Do not rely on what this card says.</span>
        </div>
      )}

      {expense.rejection_reason && (
        <div className="result-box blocked">
          <XCircleIcon className="w-4 h-4" />
          <span>Rejected by {expense.rejected_by}: {expense.rejection_reason}</span>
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
            {!isClosed && <span>· Pending with <strong>{pendingLabel(expense, committee)}</strong></span>}
            <button className="link-button" onClick={onOpenRoute}>View route</button>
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

        <SignatureEvidence expense={expense} actorId={currentActor.id} />

        {!isClosed && (
          <DecisionActions expense={expense} currentActor={currentActor} disabled={disabled} onSign={onSign} onReject={onReject} />
        )}
      </div>
    </article>
  );
}
