import React, { useState } from "react";
import { PlusIcon } from "../icons.jsx";
import { ExpenseModel } from "../models/ExpenseModel.js";

export function SubmitRequisitionView({ onSubmit, onCancel, policy }) {
  const [formPayee, setFormPayee] = useState("");
  const [formAmount, setFormAmount] = useState("");
  const [formCategory, setFormCategory] = useState("Cloud Infrastructure");
  const [formPriority, setFormPriority] = useState("STANDARD");
  const [formInvoice, setFormInvoice] = useState("");
  const [formPurpose, setFormPurpose] = useState("");

  const parsedAmount = parseFloat(formAmount) || 0;
  const doaPreview = ExpenseModel.getDoATier(
    { amount: parsedAmount, priority: formPriority },
    policy
  );

  function handleSubmit(e) {
    e.preventDefault();
    const amountNum = parseFloat(formAmount);
    if (!formPayee || isNaN(amountNum) || amountNum <= 0) {
      alert("Please enter a valid payee and disbursement amount.");
      return;
    }
    onSubmit({
      payee: formPayee,
      amount: amountNum,
      category: formCategory,
      priority: formPriority,
      invoiceRef: formInvoice,
      purpose: formPurpose,
    });
  }

  return (
    <div className="expense-card" style={{ maxWidth: "800px", margin: "0 auto", width: "100%" }}>
      <div className="expense-header">
        <div>
          <h2 style={{ fontSize: "1.25rem", fontWeight: "700" }}>Submit Expense Requisition</h2>
          <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
            Disbursements follow the Enterprise Delegation of Authority (DoA) matrix and cryptographic quorum policy.
          </p>
        </div>
        <span className={doaPreview.badgeClass}>
          {doaPreview.shortBadge} · {doaPreview.requiredSignatures} {doaPreview.requiredSignatures === 1 ? "Key" : "Keys"} Required
        </span>
      </div>

      {/* DoA Tier Preview Notice */}
      <div
        style={{
          background: "rgba(14, 21, 38, 0.7)",
          border: "1px solid var(--border-medium)",
          borderRadius: "8px",
          padding: "0.75rem 1rem",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: "0.8rem",
        }}
      >
        <div>
          <strong>Authority Classification:</strong> {doaPreview.name}
          <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: "0.15rem" }}>
            Threshold: {doaPreview.thresholdLabel} · Requires {doaPreview.stages.length} sequential workflow stages
          </div>
        </div>
        <span style={{ fontSize: "0.75rem", color: "var(--emerald-accent)" }}>
          {doaPreview.stages.map((s) => `Stage ${s.stage}: ${s.label}`).join(" ➔ ")}
        </span>
      </div>

      <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        <div className="form-grid">
          <div className="form-group">
            <label className="form-label">Beneficiary / Payee Organization</label>
            <input
              type="text"
              className="form-input"
              placeholder="e.g. Oracle Cloud Services Ltd."
              value={formPayee}
              onChange={(e) => setFormPayee(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">Disbursement Amount ($ USD)</label>
            <input
              type="number"
              className="form-input"
              placeholder="e.g. 75000"
              value={formAmount}
              onChange={(e) => setFormAmount(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">Expense Category</label>
            <select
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
            <label className="form-label">Disbursement Protocol / Priority</label>
            <select
              className="form-select"
              value={formPriority}
              onChange={(e) => setFormPriority(e.target.value)}
            >
              <option value="STANDARD">Standard Operating (Normal Review Cycle)</option>
              <option value="FAST_TRACK_EMERGENCY">⚡ Fast-Track Emergency (1h SLA Notification)</option>
              <option value="EMERGENCY_VIP">🛡️ Emergency VIP Mandate (Strict Quorum Enforced)</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label">Invoice / Contract Reference</label>
            <input
              type="text"
              className="form-input"
              placeholder="e.g. INV-2026-AP-9901"
              value={formInvoice}
              onChange={(e) => setFormInvoice(e.target.value)}
            />
          </div>

          <div className="form-group full-width">
            <label className="form-label">Business Purpose & Justification</label>
            <textarea
              className="form-textarea"
              rows="3"
              placeholder="Detail the operational necessity for this fund release..."
              value={formPurpose}
              onChange={(e) => setFormPurpose(e.target.value)}
            ></textarea>
          </div>
        </div>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
          <button type="button" className="btn btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary">
            <PlusIcon className="w-4 h-4" />
            Submit for Quorum Authorization
          </button>
        </div>
      </form>
    </div>
  );
}
