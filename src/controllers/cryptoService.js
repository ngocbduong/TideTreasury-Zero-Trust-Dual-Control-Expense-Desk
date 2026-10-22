// Cryptographic service wrapping Web Crypto API

export async function sha256(message) {
  const msgBuffer = new TextEncoder().encode(message);
  const hashBuffer = await crypto.subtle.digest("SHA-256", msgBuffer);
  const hashArray = Array.from(new Uint8Array(hashBuffer));
  return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function computeExpenseDigest(expensePayload) {
  const payload = [
    expensePayload.payee,
    expensePayload.amount.toString(),
    expensePayload.currency,
    expensePayload.category,
    expensePayload.invoiceRef,
    expensePayload.requesterId,
  ].join("|");
  return sha256(payload);
}

export async function signExpensePayload(digestHash, approver) {
  const timestamp = Date.now();
  const rawSig = `${digestHash}:${approver.id}:${approver.keyId}:${timestamp}`;
  const sigHash = await sha256(rawSig);
  return {
    approverId: approver.id,
    approverName: approver.name,
    roleTitle: approver.title,
    keyId: approver.keyId,
    timestamp,
    signature: `tide_sig_${sigHash.slice(0, 24)}`,
  };
}

export async function generateEmergentReleaseToken(expenseDigest, signatures) {
  const combined = signatures.map((s) => s.signature).join("::");
  const tokenHash = await sha256(`${expenseDigest}::${combined}`);
  return `TIDE-EMERGENT-AUTH-TOKEN-${tokenHash.slice(0, 16)}`;
}

export async function computeChainHash(prevHash, entry) {
  const payload = `${prevHash || "GENESIS_BLOCK"}|${entry.actor}|${entry.action}|${entry.timestamp}|${entry.details}`;
  return sha256(payload);
}
