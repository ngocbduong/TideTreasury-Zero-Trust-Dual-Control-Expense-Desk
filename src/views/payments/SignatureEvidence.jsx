import React, { useState } from "react";
import { CheckCircleIcon, XCircleIcon } from "../../icons.jsx";
import { verifyPayment } from "../../services/signing.js";
import { treasuryApi } from "../../services/treasuryApi.js";

function Result({ ok, yes, no }) {
  const Icon = ok ? CheckCircleIcon : XCircleIcon;
  return (
    <span className={`field-check ${ok ? "tone-good" : "tone-bad"}`}>
      <Icon className="w-4 h-4" /> {ok ? yes : no}
    </span>
  );
}

/** Checked in this browser when opened, so it does not rely on the server's word. */
export function SignatureEvidence({ expense, actorId }) {
  const [check, setCheck] = useState(null);
  const [error, setError] = useState(null);

  async function verify(event) {
    if (!event.currentTarget.open) return;
    try {
      const keys = await treasuryApi.listSigningKeys(actorId);
      setCheck(await verifyPayment(expense, keys));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    // Closes when a signature is added, so that a result never refers to older data
    <details key={expense.version} className="crypto-details" onToggle={verify}>
      <summary>Check the signatures in this browser</summary>
      {error && <p className="tone-bad">{error}</p>}
      <dl>
        <dt>Payment digest (SHA-256)</dt>
        <dd>
          {expense.digest_hash}
          {check && <Result ok={check.digestMatches} yes="Recomputed from the values on this screen" no="Does not match the values on this screen" />}
        </dd>
        {expense.signatures.map((sig, i) => (
          <React.Fragment key={sig.signer_id}>
            <dt>{sig.signer_name} ({sig.signer_role}) · {sig.algorithm} · key {sig.key_id}</dt>
            <dd>
              {sig.signature_hex.length > 200 ? `${sig.signature_hex.slice(0, 200)}… (${sig.signature_hex.length / 2} bytes)` : sig.signature_hex}
              {sig.log_seq && <span> · signed after checking the audit log up to entry {sig.log_seq}</span>}
              {check && (
                <Result
                  ok={check.signatures[i]}
                  yes="Valid signature for this payment"
                  no={sig.algorithm === "SIMULATED" ? "Simulated by an earlier version, cannot be checked" : "Not a valid signature"}
                />
              )}
            </dd>
          </React.Fragment>
        ))}
      </dl>
    </details>
  );
}
