import React, { useState } from "react";
import { KeyIcon, ShieldCheckIcon } from "../icons.jsx";
import { ExpenseModel } from "../models/ExpenseModel.js";

export function ExpenseDeskView({
  expenses,
  policy,
  committee = [],
  currentActor,
  isApprover,
  onSignExpense,
}) {
  const [showDoAMatrix, setShowDoAMatrix] = useState(false);

  return (
    <div className="expense-list">
      {/* DoA Matrix Toggle Bar */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "0.25rem",
          padding: "0.25rem 0.5rem",
        }}
      >
        <div style={{ fontSize: "0.85rem", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <ShieldCheckIcon className="w-4 h-4 text-teal" />
          <span>Active Disbursements &amp; Tiered Delegation of Authority (DoA)</span>
        </div>
        <button
          className="btn btn-secondary"
          style={{ fontSize: "0.75rem", padding: "0.35rem 0.75rem" }}
          onClick={() => setShowDoAMatrix(!showDoAMatrix)}
        >
          {showDoAMatrix ? "✕ Close DoA Policy Matrix" : "📋 View Delegation of Authority (DoA) Matrix"}
        </button>
      </div>

      {/* DoA Matrix Explainer Box */}
      {showDoAMatrix && (
        <div className="doa-matrix-box">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <h3 style={{ fontSize: "1rem", fontWeight: "700", color: "var(--text-primary)" }}>
                Enterprise Delegation of Authority (DoA) Matrix
              </h3>
              <p style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: "0.25rem" }}>
                TideCloak combines sequential stage workflows with cryptographic threshold quorums to mathematically eliminate bypass attacks.
              </p>
            </div>
            <span className="badge-disbursed" style={{ fontSize: "0.7rem" }}>
              Active Cryptographic Policy
            </span>
          </div>

          <table className="doa-table">
            <thead>
              <tr>
                <th>Authority Tier</th>
                <th>Threshold Limit</th>
                <th>Quorum Model</th>
                <th>Authorized Approvers</th>
                <th>Sequential Stage Gating</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><span className="badge-doa-t1">DoA Tier 1 (Minor)</span></td>
                <td>&lt; $5,000 USD</td>
                <td><strong>1 Key</strong> (Single Sign)</td>
                <td>Operations Lead / Dept Manager</td>
                <td>Routine Operational Review</td>
              </tr>
              <tr>
                <td><span className="badge-doa-t2">DoA Tier 2 (Opex)</span></td>
                <td>$5,000 – $100,000 USD</td>
                <td><strong>2 Keys</strong> (Dual-Control)</td>
                <td>Line Finance + CFO</td>
                <td>Stage 1: Dept Review ➔ Stage 2: CFO Approval</td>
              </tr>
              <tr>
                <td><span className="badge-doa-t3">DoA Tier 3 (Capex)</span></td>
                <td>$100,000 – $1,000,000 USD</td>
                <td><strong>2 of 4 Keys</strong> (Quorum)</td>
                <td>CFO + CCO or Lead Auditor</td>
                <td>Stage 1: Treasury Review ➔ Stage 2: Governance Sign-off</td>
              </tr>
              <tr>
                <td><span className="badge-doa-t4">DoA Tier 4 (VIP / M&amp;A)</span></td>
                <td>&gt; $1,000,000 USD or VIP Mandate</td>
                <td><strong>3 of 4 Keys</strong> (Super-Quorum)</td>
                <td>CEO + CFO + CCO/Auditor</td>
                <td>Stage 1: Finance ➔ Stage 2: Compliance ➔ Stage 3: CEO Ratification</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}

      {expenses.map((expense) => {
        const hasSigned = expense.signatures.some((s) => s.approverId === currentActor.id);
        const isRequester = expense.requesterId === currentActor.id;
        const isDisbursed = expense.status === "DISBURSED";
        const requiredQuorum = ExpenseModel.getRequiredQuorum(expense, policy);
        const doaTier = ExpenseModel.getDoATier(expense, policy);
        const validation = ExpenseModel.canUserSign(expense, currentActor, committee, policy);
        const activeStage =
          !isDisbursed && expense.signatures.length < doaTier.stages.length
            ? doaTier.stages[expense.signatures.length]
            : null;

        return (
          <div key={expense.id} className="expense-card">
            <div className="expense-header">
              <div className="expense-title-group">
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                  <span className="expense-id-tag">
                    {expense.id} · Submitted by {expense.requesterName} (
                    {new Date(expense.submittedAt).toLocaleDateString()})
                  </span>
                  <span className={doaTier.badgeClass}>
                    {doaTier.shortBadge}
                  </span>
                  {expense.priority === "EMERGENCY_VIP" && (
                    <span className="badge-blocked" style={{ fontSize: "0.68rem", padding: "0.15rem 0.45rem" }}>
                      ⚡ VIP SUPER-QUORUM (3 KEYS REQUIRED)
                    </span>
                  )}
                  {expense.priority === "FAST_TRACK_EMERGENCY" && (
                    <span className="badge-pending" style={{ fontSize: "0.68rem", padding: "0.15rem 0.45rem" }}>
                      ⚡ FAST-TRACK 1H SLA
                    </span>
                  )}
                </div>
                <h3 className="expense-payee">{expense.payee}</h3>
                <p className="expense-purpose">{expense.purpose}</p>
                <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.25rem" }}>
                  <span className="expense-id-tag">Ref: {expense.invoiceRef}</span>
                  <span className="expense-id-tag">·</span>
                  <span className="expense-id-tag">
                    Digest: {expense.digestHash.slice(0, 16)}...
                  </span>
                </div>
              </div>

              <div className="expense-amount-group">
                <div className="expense-amount">${expense.amount.toLocaleString()}</div>
                <span className="expense-category-pill">{expense.category}</span>
              </div>
            </div>

            {expense.priority === "EMERGENCY_VIP" && (
              <div style={{ fontSize: "0.75rem", color: "var(--amber-accent)", background: "rgba(245, 158, 11, 0.08)", padding: "0.45rem 0.75rem", borderRadius: "6px", border: "1px solid rgba(245, 158, 11, 0.25)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <span>🛡️</span>
                <span><strong>VIP Super-Quorum &amp; AI Deepfake Defense:</strong> Mega-disbursements (&gt;$1M or VIP mandates) strictly require <strong>3 independent cryptographic keys (CEO + CFO + CCO/Auditor)</strong>. Even if an attacker impersonates the CEO via AI voice cloning or compromises a single executive key, funds cannot be released unilaterally without 3 matching threshold signatures.</span>
              </div>
            )}

            {/* Sequential Stage Stepper Timeline */}
            <div className="doa-stepper-container">
              <div className="doa-stepper-header">
                <span>
                  <strong>Delegation of Authority Workflow:</strong> {doaTier.name}
                </span>
                <span>
                  {isDisbursed
                    ? "✓ All workflow stages cryptographically fulfilled"
                    : `Active Stage ${Math.min(expense.signatures.length + 1, doaTier.stages.length)} of ${doaTier.stages.length}`}
                </span>
              </div>

              <div className="doa-stages-track">
                {doaTier.stages.map((stg, idx) => {
                  const isCompleted = isDisbursed || idx < expense.signatures.length;
                  const isActive = !isDisbursed && idx === expense.signatures.length;
                  const statusClass = isCompleted ? "completed" : isActive ? "active" : "pending";
                  const signingRecord = expense.signatures[idx];

                  return (
                    <React.Fragment key={stg.stage}>
                      <div className="doa-stage-item">
                        <div className={`doa-stage-pill ${statusClass}`}>
                          <div className="doa-stage-top-row">
                            <span>
                              {isCompleted ? "✓" : isActive ? "▶" : "○"} Stage {stg.stage}: {stg.label}
                            </span>
                            {isCompleted && (
                              <span style={{ fontSize: "0.65rem", fontWeight: 700 }}>SIGNED</span>
                            )}
                            {isActive && (
                              <span style={{ fontSize: "0.65rem", fontWeight: 700, color: "var(--amber-accent)" }}>
                                CURRENT
                              </span>
                            )}
                          </div>
                          <div className="doa-stage-role">
                            {signingRecord ? (
                              <span>
                                Signer: <strong>{signingRecord.approverName}</strong>
                              </span>
                            ) : (
                              <span>Role: {stg.targetRole}</span>
                            )}
                          </div>
                        </div>
                      </div>
                      {idx < doaTier.stages.length - 1 && (
                        <span className="doa-stage-connector">➔</span>
                      )}
                    </React.Fragment>
                  );
                })}
              </div>
            </div>

            {/* Quorum Progress Bar & Signatures */}
            <div className="expense-quorum-section">
              <div className="quorum-status-row">
                <div className="quorum-status-label">
                  <KeyIcon className="w-4 h-4" />
                  <span>
                    Threshold Signatures: {expense.signatures.length} / {requiredQuorum} required
                  </span>
                </div>

                {isDisbursed ? (
                  <span className="badge-disbursed">Disbursed (Quorum Fulfilled)</span>
                ) : (
                  <span className="badge-pending">
                    Pending Quorum ({expense.signatures.length}/{requiredQuorum} Signatures)
                  </span>
                )}
              </div>

              {/* Cryptographic Signature Chips */}
              <div className="signatures-flow">
                {expense.signatures.map((sig, idx) => (
                  <div key={idx} className="signature-chip">
                    <span className="sig-verified-dot"></span>
                    <strong>{sig.approverName}</strong> ({sig.roleTitle})
                    <span className="sig-hash-mono">[{sig.signature}]</span>
                  </div>
                ))}

                {!isDisbursed && expense.signatures.length === 0 && (
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                    No committee signatures attached yet.
                  </span>
                )}
              </div>

              {/* Disbursed Emergent Token */}
              {isDisbursed && expense.disbursementToken && (
                <div className="token-container">
                  <span>
                    <strong>Emergent Release Token:</strong> {expense.disbursementToken}
                  </span>
                  <span style={{ fontSize: "0.75rem", color: "var(--emerald-accent)" }}>
                    Cryptographically verified for banking settlement
                  </span>
                </div>
              )}

              {/* Action Row */}
              {!isDisbursed && (
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginTop: "0.5rem",
                    gap: "1rem",
                  }}
                >
                  <div style={{ fontSize: "0.775rem", color: "var(--text-secondary)", flex: 1 }}>
                    {isRequester ? (
                      <span style={{ color: "var(--amber-accent)" }}>
                        You submitted this claim. Four-Eyes policy prevents you from approving it.
                      </span>
                    ) : isApprover ? (
                      hasSigned ? (
                        <span style={{ color: "var(--emerald-accent)" }}>
                          ✓ You have already signed this claim. Awaiting remaining committee signatures.
                        </span>
                      ) : !validation.allowed ? (
                        <span style={{ color: "var(--amber-accent)" }}>
                          🔒 {validation.reason}
                        </span>
                      ) : (
                        <span style={{ color: "var(--emerald-accent)" }}>
                          ✓ You are authorized to sign <strong>Stage {activeStage?.stage}: {activeStage?.label}</strong> with your Tide key.
                        </span>
                      )
                    ) : (
                      <span style={{ color: "var(--text-muted)" }}>
                        Your active identity does not have Quorum signing privileges.
                      </span>
                    )}
                  </div>

                  <button
                    className="btn btn-sign"
                    disabled={isDisbursed || hasSigned || isRequester || !isApprover || !validation.allowed}
                    onClick={() => onSignExpense(expense)}
                    style={{
                      opacity: (!isDisbursed && !hasSigned && !isRequester && isApprover && !validation.allowed) ? 0.5 : 1,
                      cursor: (!isDisbursed && !hasSigned && !isRequester && isApprover && !validation.allowed) ? "not-allowed" : undefined,
                      whiteSpace: "nowrap",
                    }}
                  >
                    <KeyIcon className="w-4 h-4" />
                    {hasSigned
                      ? `Signed by ${currentActor.name}`
                      : validation.allowed
                        ? `Sign Stage ${activeStage?.stage} with Tide Key (${currentActor.name})`
                        : validation.isStageGated
                          ? `Stage ${activeStage?.stage} Locked (${activeStage?.targetRole})`
                          : `Sign with Tide Key (${currentActor.name})`}
                  </button>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
