// Real signatures with the Web Crypto API. Each approver's private key is created in this browser, cannot
// be exported, and never leaves it. The server stores public keys and checks what is sent.

import { checkLog } from "./auditLog.js";
import { useStore } from "./browserStore.js";
import { sha256 } from "./sha256.js";
import { treasuryApi } from "./treasuryApi.js";

const CURVE = { name: "ECDSA", namedCurve: "P-256" };
const SIGN = { name: "ECDSA", hash: "SHA-256" };
export const ALGORITHM = "ECDSA-P256-SHA256";

const encode = (text) => new TextEncoder().encode(text);
const toHex = (buffer) => [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
const fromHex = (hex) => Uint8Array.from(hex.match(/../g) ?? [], (pair) => parseInt(pair, 16));
const toBase64 = (buffer) => btoa(String.fromCharCode(...new Uint8Array(buffer)));
const fromBase64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));

// ── The bytes that are signed. Must match backend/app/domain (checked by signing.test.js) ──

/** JSON as Python writes it: ASCII only, and amounts always with a decimal point. */
function canonicalPayment(expense) {
  const text = (value) =>
    JSON.stringify(value ?? null).replace(/[^ -~]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
  const amount = Number.isInteger(expense.amount) ? `${expense.amount}.0` : String(expense.amount);
  const fields = {
    amount,
    category: text(expense.category),
    currency: text(expense.currency),
    digest_version: "2",
    iban_or_account: text(expense.iban_or_account),
    invoice_ref: text(expense.invoice_ref),
    invoice_sha256: text(expense.invoice_sha256),
    payee: text(expense.payee),
    prepared_by: text(expense.prepared_by),
    priority: text(expense.priority),
    purpose: text(expense.purpose),
    requester_id: text(expense.requester_id),
  };
  return `{${Object.entries(fields).map(([name, value]) => `"${name}":${value}`).join(",")}}`;
}

export const paymentDigest = (expense) => sha256(canonicalPayment(expense));

/** `seen` is the newest log entry this browser has checked. Signatures of older versions do not have it. */
export const approvalMessage = (expenseId, digest, signerId, signerRole, seen) => {
  const payment = `${expenseId}\n${digest}\n${signerId}\n${signerRole}`;
  return seen ? `TideTreasury approval v2\n${payment}\n${seen.seq}\n${seen.hash}` : `TideTreasury approval v1\n${payment}`;
};

const enrolmentMessage = (actorId, publicKey) => `TideTreasury key enrolment v1\n${actorId}\n${publicKey}`;

export const revocationMessage = (keyId, revokerId) => `TideTreasury key revocation v1\n${keyId}\n${revokerId}`;

async function signText(privateKey, text) {
  return toHex(await crypto.subtle.sign(SIGN, privateKey, encode(text)));
}

// ── Keys kept in this browser ──

/** { privateKey, publicKey (base64), id } or undefined. Structured cloning keeps the key non-extractable. */
export const localKey = (actorId) => useStore("keys", "readonly", (store) => store.get(actorId));

async function createKey() {
  const pair = await crypto.subtle.generateKey(CURVE, false, ["sign", "verify"]);
  const spki = await crypto.subtle.exportKey("spki", pair.publicKey);
  const id = `P256-${toHex(await crypto.subtle.digest("SHA-256", spki)).slice(0, 32)}`;
  return { privateKey: pair.privateKey, publicKey: toBase64(spki), id };
}

async function register(key, actorId) {
  const proof = await signText(key.privateKey, enrolmentMessage(actorId, key.publicKey));
  return treasuryApi.enrolSigningKey(key.publicKey, proof, actorId);
}

/** This person's key, created and registered on first use. */
export async function ensureKey(actor) {
  const registered = await treasuryApi.listSigningKeys(actor.id);
  const active = registered.find((k) => k.actor_id === actor.id && !k.revoked_at);
  let key = await localKey(actor.id);
  if (active) {
    if (key?.id === active.id) return key;
    throw new Error(
      `This browser does not hold ${actor.name}'s signing key. Use the browser that created it, or ask another committee member to revoke it in Security overview.`
    );
  }
  if (!key || registered.some((k) => k.id === key.id)) {
    key = await createKey();
    await useStore("keys", "readwrite", (store) => store.put(key, actor.id));
  }
  await register(key, actor.id);
  return key;
}

// ── Signing and checking ──

/** Signs the payment as shown on this screen, not whatever digest the server sends. */
export async function signPayment(expense, actor) {
  const digest = await paymentDigest(expense);
  if (digest !== expense.digest_hash) {
    throw new Error(`${expense.id} does not match its digest, so nothing was signed. Its stored values may have been changed.`);
  }
  const key = await ensureKey(actor);
  const log = await checkLog(actor.id);
  if (!log.valid) throw new Error(`Nothing was signed, because the audit log is not the one this browser saw before. ${log.reason}`);
  const signature = await signText(key.privateKey, approvalMessage(expense.id, digest, actor.id, actor.role, log.newest));
  return treasuryApi.signExpense(expense.id, signature, log.newest, actor.id);
}

/** Signed as well: a stolen login alone must not be able to make room for a new key. */
export async function revokeKey(keyId, actor) {
  const own = await ensureKey(actor);
  return treasuryApi.revokeSigningKey(keyId, await signText(own.privateKey, revocationMessage(keyId, actor.id)), actor.id);
}

/** For the attack tests: a well-formed signature by someone who does not have the approver's key. */
export async function attackWithOwnKey(expense, actor) {
  const key = await createKey();
  const seen = { seq: 1, hash: "0".repeat(64) };
  const message = approvalMessage(expense.id, expense.digest_hash, actor.id, actor.role, seen);
  return {
    sign: async () => treasuryApi.signExpense(expense.id, await signText(key.privateKey, message), seen, actor.id),
    replaceKey: () => register(key, actor.id),
  };
}

/** Recomputes the digest and checks every signature here, without asking the server for a verdict. */
export async function verifyPayment(expense, keys) {
  const digest = await paymentDigest(expense);
  const signatures = await Promise.all(
    expense.signatures.map(async (sig) => {
      const key = keys.find((k) => k.id === sig.key_id && k.actor_id === sig.signer_id);
      if (!key || sig.algorithm !== ALGORITHM) return false;
      const publicKey = await crypto.subtle.importKey("spki", fromBase64(key.public_key), CURVE, false, ["verify"]);
      const message = approvalMessage(expense.id, digest, sig.signer_id, sig.signer_role, sig.log_seq && { seq: sig.log_seq, hash: sig.log_hash });
      return crypto.subtle.verify(SIGN, publicKey, fromHex(sig.signature_hex), encode(message));
    })
  );
  return { digestMatches: digest === expense.digest_hash, signatures };
}
