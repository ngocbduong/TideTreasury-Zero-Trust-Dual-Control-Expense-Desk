import React, { useEffect, useState } from "react";
import { PlusIcon } from "../../icons.jsx";
import { seatLabel, tierFor } from "./approvalLabels.js";

export function SubmitRequisitionView({ onSubmit, onCancel, onPreviewQuorum, busy }) {
  const [formPayee, setFormPayee] = useState("");
  const [formIban, setFormIban] = useState("");
  const [formAmount, setFormAmount] = useState("");
  const [formCategory, setFormCategory] = useState("Cloud Infrastructure");
  const [formPriority, setFormPriority] = useState("STANDARD");
  const [formInvoice, setFormInvoice] = useState("");
  const [formPurpose, setFormPurpose] = useState("");
  const [preview, setPreview] = useState(null);

  const amount = Number(formAmount);

  // The server decides which signatures are needed; ask it once typing pauses
  useEffect(() => {
    setPreview(null);
    if (!(amount > 0)) return undefined;
    let current = true;
    const timer = setTimeout(async () => {
      const result = await onPreviewQuorum(amount, formPriority);
      if (current) setPreview(result);
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [amount, formPriority, onPreviewQuorum]);

  function handleSubmit(e) {
    e.preventDefault();
    onSubmit({
      payee: formPayee.trim(),
      iban: formIban.trim(),
      amount,
      category: formCategory,
      priority: formPriority,
      invoiceRef: formInvoice.trim(),
      purpose: formPurpose.trim(),
    });
  }

  return (
    <div className="expense-card" style={{ maxWidth: "800px", margin: "0 auto", width: "100%" }}>
      <div className="expense-header">
        <div>
          <h2 style={{ fontSize: "1.25rem", fontWeight: "700" }}>New payment request</h2>
          <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
            The amount and priority decide who has to sign before the money is released.
          </p>
        </div>
        {preview && <span className={tierFor(preview.required_quorum).badgeClass}>{tierFor(preview.required_quorum).label}</span>}
      </div>

      <div className="doa-stepper-container" aria-live="polite">
        {preview ? (
          <span>
            <strong>Needs {preview.required_quorum} signature{preview.required_quorum > 1 ? "s" : ""}:</strong>{" "}
            {preview.seats.map((seat) => seatLabel(seat.roles).who).join(" + ")}
          </span>
        ) : (
          <span className="text-muted">Enter an amount to see who must sign.</span>
        )}
      </div>

      <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        <div className="form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="form-payee">Beneficiary / Payee Organization</label>
            <input
              id="form-payee"
              type="text"
              className="form-input"
              placeholder="e.g. Oracle Cloud Services Ltd."
              maxLength={120}
              value={formPayee}
              onChange={(e) => setFormPayee(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="form-amount">Disbursement Amount ($ USD)</label>
            <input
              id="form-amount"
              type="number"
              className="form-input"
              placeholder="e.g. 75000"
              min="0.01"
              step="0.01"
              value={formAmount}
              onChange={(e) => setFormAmount(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="form-category">Expense Category</label>
            <select
              id="form-category"
              className="form-select"
              value={formCategory}
              onChange={(e) => setFormCategory(e.target.value)}
            >
              <option value="Cloud Infrastructure">Cloud Infrastructure</option>
              <option value="Compliance & Audit">Compliance & Audit</option>
              <option value="Data Center Capex">Data Center Capex</option>
              <option value="Legal & Advisory">Legal & Advisory</option>
              <option value="Treasury Wire Transfer">Treasury Wire Transfer</option>
              <option value="Emergency VIP / M&A Acquisition">Emergency VIP / M&A Acquisition</option>
              <option value="Emergency Cyber Incident">Emergency Cyber Incident</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="form-priority">Disbursement Protocol / Priority</label>
            <select
              id="form-priority"
              className="form-select"
              value={formPriority}
              onChange={(e) => setFormPriority(e.target.value)}
            >
              <option value="STANDARD">Standard Operating (Normal Review Cycle)</option>
              <option value="EMERGENCY_VIP">Emergency VIP Mandate (Strict Quorum Enforced)</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="form-iban">Beneficiary IBAN / Account</label>
            <input
              id="form-iban"
              type="text"
              className="form-input"
              placeholder="e.g. DE89370400440532013000"
              minLength={4}
              maxLength={64}
              value={formIban}
              onChange={(e) => setFormIban(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="form-invoice">Invoice / Contract Reference</label>
            <input
              id="form-invoice"
              type="text"
              className="form-input"
              placeholder="e.g. INV-2026-AP-9901"
              value={formInvoice}
              onChange={(e) => setFormInvoice(e.target.value)}
              maxLength={80}
              required
            />
          </div>

          <div className="form-group full-width">
            <label className="form-label" htmlFor="form-purpose">Business Purpose & Justification</label>
            <textarea
              id="form-purpose"
              className="form-textarea"
              rows="3"
              placeholder="Detail the operational necessity for this fund release..."
              value={formPurpose}
              onChange={(e) => setFormPurpose(e.target.value)}
              maxLength={500}
            ></textarea>
          </div>
        </div>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
          <button type="button" className="btn btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            <PlusIcon className="w-4 h-4" />
            {busy ? "Submitting..." : "Submit for approval"}
          </button>
        </div>
      </form>
    </div>
  );
}
