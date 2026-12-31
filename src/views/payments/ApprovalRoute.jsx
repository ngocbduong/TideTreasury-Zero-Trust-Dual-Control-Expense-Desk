import React from "react";
import { CheckCircleIcon, LockIcon, UsersIcon, XCircleIcon } from "../../icons.jsx";
import { isOpen } from "../../controllers/useExpenseDesk.js";
import { formatMoney, openSeats, pendingLabel, readerLabel, seatLabel } from "./approvalLabels.js";

const STEP_ICONS = { done: CheckCircleIcon, now: UsersIcon, next: LockIcon, stopped: XCircleIcon };

function routeSteps(expense, committee) {
  const open = isOpen(expense);
  const waiting = openSeats(expense, committee);
  const steps = [];
  if (expense.prepared_by) steps.push({ title: "Invoice read", who: readerLabel(expense.prepared_by).who, note: "Values checked by code", state: "done" });
  steps.push({ title: "Submitted", who: expense.requester_name, note: "Requester, cannot sign", state: "done" });

  for (const seat of expense.approval.seats) {
    const { name, who } = seatLabel(seat.roles);
    if (seat.signed_by) {
      steps.push({ title: name, who: seat.signed_by, note: "Signed", state: "done" });
      continue;
    }
    const index = waiting.findIndex((w) => w.seat === seat);
    const { people } = waiting[index];
    const everyone = people.length > 2;
    steps.push({
      title: name,
      who: everyone ? who : people.map((p) => p.name).join(" or ") || "Nobody available",
      note: !open ? "Not signed" : index === 0 ? "Pending here" : "Still needed",
      state: open && index === 0 ? "now" : "next",
    });
  }

  if (expense.status === "REJECTED" || expense.status === "BLOCKED") {
    steps.push({ title: expense.status === "REJECTED" ? "Rejected" : "Blocked", who: expense.rejected_by ?? "Server", note: "Not paid", state: "stopped" });
  } else {
    const paid = expense.status === "DISBURSED" && !expense.log_problem;
    steps.push({ title: "Paid", who: expense.payee, note: paid ? "Released" : "After the last signature", state: paid ? "done" : "next" });
  }
  return steps;
}

/** Where one payment request is now, and who has to act next. */
export function ApprovalRoute({ expense, committee, currentActor, disabled, onSwitchActor }) {
  const { approval } = expense;
  const waiting = isOpen(expense) ? openSeats(expense, committee) : [];
  const [next] = waiting;
  const others = next ? next.people.filter((p) => p.id !== currentActor.id) : [];

  return (
    <section className="card page-section" aria-label={`Approval route of ${expense.id}`}>
      <div className="expense-header">
        <div>
          <h3>{expense.payee}</h3>
          <span className="expense-id-tag">{expense.id} · Ref: {expense.invoice_ref} · Account: {expense.iban_or_account}</span>
        </div>
        <div className="expense-amount">{formatMoney(expense.amount, expense.currency)}</div>
      </div>

      <div className={`route-status ${next ? "" : "closed"}`} aria-live="polite">
        {next && <span>Pending with</span>}
        <strong>{pendingLabel(expense, committee)}</strong>
        <span>{expense.signatures.length} of {approval.required_quorum} signed</span>
      </div>

      <ol className="route">
        {routeSteps(expense, committee).map((step, i) => {
          const Icon = STEP_ICONS[step.state];
          return (
            <li key={i} className={`route-step ${step.state}`} aria-current={step.state === "now" ? "step" : undefined}>
              <span className="route-disc"><Icon className="w-5 h-5" /></span>
              <span className="route-title">{step.title}</span>
              <span className="route-who">{step.who}</span>
              <span className="route-note">{step.note}</span>
            </li>
          );
        })}
      </ol>

      {expense.rejection_reason && <p className="section-note">Reason: {expense.rejection_reason}</p>}
      {next && (
        <div className="route-actions">
          <span className={approval.can_sign ? "sign-hint ready" : "sign-hint"}>
            {approval.can_sign
              ? `Your turn, ${currentActor.name}. Read the payment details below, then sign or reject.`
              : `You are signed in as ${currentActor.name}. ${approval.reason}`}
          </span>
          {!approval.can_sign && onSwitchActor &&
            others.map((p) => (
              <button key={p.id} className={`btn ${others.length > 2 ? "btn-secondary" : "btn-primary"}`} disabled={disabled} onClick={() => onSwitchActor(p.id)}>
                Switch to {p.name} ({p.role})
              </button>
            ))}
        </div>
      )}
    </section>
  );
}
