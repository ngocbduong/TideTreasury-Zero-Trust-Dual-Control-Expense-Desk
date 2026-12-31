import React, { useEffect, useState } from "react";
import { CheckCircleIcon, ShieldAlertIcon } from "../../icons.jsx";
import { isOpen } from "../../controllers/useExpenseDesk.js";
import { treasuryApi } from "../../services/treasuryApi.js";
import { formatMoney } from "./approvalLabels.js";
import { DecisionActions } from "./DecisionActions.jsx";
import { InvoiceText } from "./InvoiceText.jsx";
import { SignatureEvidence } from "./SignatureEvidence.jsx";

const CHECKED = ["payee", "amount", "iban_or_account", "invoice_ref"];

/** What an approver reads before signing: the payment on the left, the invoice it came from on the right. */
export function PaymentDetails({ expense, expenses, currentActor, disabled, onSign, onReject }) {
  const [invoice, setInvoice] = useState(null);
  const [error, setError] = useState(null);
  const hasInvoice = Boolean(expense.prepared_by);

  // Mounted again for every request and identity, so nothing carries over
  useEffect(() => {
    if (!hasInvoice) return undefined;
    let current = true;
    treasuryApi.sourceInvoice(expense.id, currentActor.id).then(
      (result) => current && setInvoice(result),
      (err) => current && setError(err.message)
    );
    return () => {
      current = false;
    };
  }, [expense.id, currentActor.id, hasInvoice]);

  const paidBefore = expenses.filter(
    (e) => e.id !== expense.id && e.status === "DISBURSED" && e.payee === expense.payee && e.iban_or_account === expense.iban_or_account
  ).length;
  const { approval } = expense;
  const usd = expense.currency !== "USD" && approval.amount_usd !== null ? ` (about ${formatMoney(approval.amount_usd, "USD")})` : "";

  // Flags were fixed when the request was submitted; lines only say where to look
  const check = (field) => {
    if (!invoice) return null;
    const flagged = expense.risk_flags.some((f) => f.rule_id.startsWith(`AI-DRAFT-${field.toUpperCase()}-`));
    const line = invoice.lines[field];
    return { ok: !flagged && Boolean(line), text: `${flagged ? "Check this" : line ? "Matches the invoice" : "Not in the invoice"}${line ? `, line ${line}` : ""}` };
  };

  const facts = [
    { label: "Payee", value: expense.payee, check: check("payee") },
    { label: "Amount", value: `${formatMoney(expense.amount, expense.currency)}${usd}`, mono: true, check: check("amount") },
    { label: "Account", value: expense.iban_or_account, mono: true, check: check("iban_or_account") },
    { label: "Invoice number", value: expense.invoice_ref, mono: true, check: check("invoice_ref") },
    {
      label: "Payment history",
      value: paidBefore ? `Paid ${paidBefore} time${paidBefore === 1 ? "" : "s"} before on this account` : "No other payment to this account in the requests you can see",
    },
    { label: "Purpose", value: expense.purpose || "Not given" },
    { label: "Category", value: `${expense.category}${expense.priority === "EMERGENCY_VIP" ? " · Emergency VIP" : ""}` },
    { label: "Requested by", value: `${expense.requester_name}, ${new Date(expense.created_at).toLocaleString()}` },
  ];

  return (
    <section className="card page-section">
      <h3>Payment details</h3>

      {expense.risk_flags.map((flag) => (
        <div key={flag.rule_id} className="notice-amber">
          <ShieldAlertIcon className="w-4 h-4" />
          <span><strong>{flag.severity}</strong> · {flag.message}</span>
        </div>
      ))}

      <div className="draft-columns">
        <dl className="payment-facts">
          {facts.map(({ label, value, mono, check: result }) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>
                <span className={mono ? "mono" : undefined}>{value}</span>
                {result && (
                  <span className={`field-check ${result.ok ? "tone-good" : "tone-warn"}`}>
                    {result.ok ? <CheckCircleIcon className="w-4 h-4" /> : <ShieldAlertIcon className="w-4 h-4" />}
                    {result.text}
                  </span>
                )}
              </dd>
            </div>
          ))}
        </dl>

        <div>
          <h4 className="form-label">Original invoice{invoice && `: ${invoice.filename}`}</h4>
          {invoice && <InvoiceText text={invoice.text} usedLines={new Set(CHECKED.map((f) => invoice.lines[f]))} warnLines={invoice.contradicting_lines} />}
          {hasInvoice && !invoice && <p className="section-note">{error ?? "Loading..."}</p>}
          {!hasInvoice && (
            <p className="section-note">No invoice attached. {expense.requester_name} typed these values in New request; ask for the invoice if in doubt.</p>
          )}
        </div>
      </div>

      {expense.signatures.length > 0 && <SignatureEvidence expense={expense} actorId={currentActor.id} />}

      {isOpen(expense) && (approval.can_sign || approval.can_reject) && (
        <DecisionActions expense={expense} currentActor={currentActor} disabled={disabled} onSign={onSign} onReject={onReject} />
      )}
    </section>
  );
}
