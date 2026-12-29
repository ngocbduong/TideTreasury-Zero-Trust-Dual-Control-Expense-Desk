import React, { useState } from "react";
import { KeyIcon, LockIcon } from "../../icons.jsx";

/** Sign or reject one open request. What the actor may do comes from the server. */
export function DecisionActions({ expense, currentActor, disabled, onSign, onReject }) {
  const [reason, setReason] = useState(null); // null: the rejection form is closed
  const { approval } = expense;

  return (
    <>
      <div className="sign-row">
        <span className={approval.can_sign ? "sign-hint ready" : "sign-hint"}>
          {approval.can_sign ? (
            `You can sign as ${currentActor.role}. Signatures may be given in any order.`
          ) : (
            <><LockIcon className="w-4 h-4" /> {approval.reason}</>
          )}
        </span>
        {approval.can_reject && reason === null && (
          <button className="btn btn-secondary" disabled={disabled} onClick={() => setReason("")}>Reject</button>
        )}
        <button className="btn btn-sign" disabled={disabled || !approval.can_sign} onClick={() => onSign(expense)}>
          <KeyIcon className="w-4 h-4" />
          {approval.code === "DUPLICATE_SIGNATURE" ? "Signed" : "Sign payment"}
        </button>
      </div>
      {reason !== null && (
        <form className="sign-row" onSubmit={(e) => { e.preventDefault(); onReject(expense, reason); }}>
          <input
            className="form-input reject-reason"
            aria-label={`Reason for rejecting ${expense.id}`}
            placeholder="Why is this rejected? The requester will see it."
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            minLength={3}
            maxLength={500}
            autoFocus
            required
          />
          <button type="button" className="btn btn-secondary" onClick={() => setReason(null)}>Cancel</button>
          <button type="submit" className="btn btn-danger" disabled={disabled}>Confirm rejection</button>
        </form>
      )}
    </>
  );
}
