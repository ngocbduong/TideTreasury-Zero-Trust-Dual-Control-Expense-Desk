import React, { useEffect, useState } from "react";
import { ensureKey, localKey, revokeKey } from "../../services/signing.js";
import { treasuryApi } from "../../services/treasuryApi.js";

export function SigningKeys({ currentActor, canRevoke, notify }) {
  const [keys, setKeys] = useState([]);
  const [held, setHeld] = useState(new Set());
  const [error, setError] = useState(null);

  async function load() {
    const next = await treasuryApi.listSigningKeys(currentActor.id);
    const local = await Promise.all(next.map((k) => localKey(k.actor_id)));
    setKeys(next);
    // A key that is being replaced still counts as held
    setHeld(new Set(local.filter(Boolean).flatMap((k) => [k.id, k.previous?.id])));
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, [currentActor.id]);

  async function revoke(key) {
    try {
      await revokeKey(key.id, currentActor);
      notify("success", `${key.actor_name}'s key was revoked. Its signatures on unpaid requests no longer count. A new key is created at their next signature.`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function replaceOwn() {
    try {
      await ensureKey(currentActor);
      notify("success", "Your key was replaced. Sign your open requests again.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card page-section">
      <h3>Signing keys</h3>
      <p className="section-note">
        ECDSA P-384 together with ML-DSA-65 (post-quantum): both signatures must be valid. Each approver&apos;s private keys are
        created in their browser at the first signature and cannot be exported. The server only has the public keys below. Replacing a key needs another committee member, who signs for it with their own key.
      </p>
      {error && <div className="result-box blocked" role="alert">{error}</div>}
      {keys.length === 0 ? (
        <p className="section-note">No keys yet. The first signature creates one.</p>
      ) : (
        <div className="table-scroll">
          <table className="doa-table">
            <thead>
              <tr><th>Holder</th><th>Key</th><th>Registered</th><th>Private key</th><th>Status</th></tr>
            </thead>
            <tbody>
              {keys.map((k) => (
                <tr key={k.id}>
                  <td>{k.actor_name}</td>
                  <td className="mono">{k.id}</td>
                  <td>{new Date(k.created_at).toLocaleString()}</td>
                  <td>{k.revoked_at ? "No longer used" : held.has(k.id) ? "In this browser" : "In another browser"}</td>
                  <td>
                    {k.revoked_at ? (
                      `Revoked by ${k.revoked_by}`
                    ) : canRevoke && k.actor_id !== currentActor.id ? (
                      <button className="btn btn-secondary" onClick={() => revoke(k)}>Revoke</button>
                    ) : k.actor_id === currentActor.id && !k.public_key.includes(".") ? (
                      <button className="btn btn-secondary" onClick={replaceOwn}>Replace P-256 key</button>
                    ) : (
                      "Active"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
