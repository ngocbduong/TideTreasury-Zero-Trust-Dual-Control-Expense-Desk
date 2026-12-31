// Real signatures with the Web Crypto API. Each approver's private keys are created in this browser, cannot
// be exported, and never leave it. The server stores public keys and checks what is sent.
//
// Every signature is made twice: with ECDSA P-384, and with ML-DSA-65, which is meant to withstand quantum
// computers. Both must be valid, so breaking one algorithm is not enough to forge a signature.

import { checkLog } from "./auditLog.js";
import { useStore } from "./browserStore.js";
import { sha256 } from "./sha256.js";
import { treasuryApi } from "./treasuryApi.js";

const P384 = { key: { name: "ECDSA", namedCurve: "P-384" }, sign: { name: "ECDSA", hash: "SHA-384" } };
const ML_DSA = { key: { name: "ML-DSA-65" }, sign: { name: "ML-DSA-65" } };
const P384_LENGTH = 96;
// Of older versions. Still checked, and used once more to introduce the new key
const P256 = { key: { name: "ECDSA", namedCurve: "P-256" }, sign: { name: "ECDSA", hash: "SHA-256" } };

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

const replacementMessage = (oldKeyId, newKeyId) => `TideTreasury key replacement v1\n${oldKeyId}\n${newKeyId}`;

const signWith = async (algorithm, privateKey, text) => toHex(await crypto.subtle.sign(algorithm.sign, privateKey, encode(text)));

const signText = async (key, text) =>
  (await signWith(P384, key.classical, text)) + (await signWith(ML_DSA, key.postQuantum, text));

// ── Keys kept in this browser ──

/**
 * { classical, postQuantum, publicKey, id } or undefined. Structured cloning keeps the private keys non-extractable.
 * Older versions stored { privateKey, publicKey, id }.
 */
export const localKey = (actorId) => useStore("keys", "readonly", (store) => store.get(actorId));

async function createKey() {
  const create = (algorithm) => crypto.subtle.generateKey(algorithm.key, false, ["sign", "verify"]);
  const classical = await create(P384);
  const postQuantum = await create(ML_DSA).catch(() => {
    throw new Error("This browser cannot make post-quantum signatures (ML-DSA). Use a current version of Chrome to approve payments.");
  });
  const spki = await Promise.all([classical, postQuantum].map((pair) => crypto.subtle.exportKey("spki", pair.publicKey)));
  const hash = await crypto.subtle.digest("SHA-256", await new Blob(spki).arrayBuffer());
  return {
    classical: classical.privateKey,
    postQuantum: postQuantum.privateKey,
    publicKey: spki.map(toBase64).join("."),
    id: `PQ-${toHex(hash).slice(0, 32)}`,
  };
}

async function register(key, actorId, replacement) {
  const proof = await signText(key, enrolmentMessage(actorId, key.publicKey));
  return treasuryApi.enrolSigningKey(key.publicKey, proof, replacement, actorId);
}

const isOutdated = (key) => !key.publicKey.includes(".");

/** The old key introduces the new one. It is kept until the server has agreed, so that a failed attempt can be repeated. */
async function replaceOutdated(stored, actorId) {
  const old = stored.previous ?? stored;
  const key = stored.previous ? stored : { ...(await createKey()), previous: old };
  await useStore("keys", "readwrite", (store) => store.put(key, actorId));
  await register(key, actorId, await signWith(P256, old.privateKey, replacementMessage(old.id, key.id)));
  const { previous, ...current } = key;
  await useStore("keys", "readwrite", (store) => store.put(current, actorId));
  return current;
}

/** This person's key, created and registered on first use. */
export async function ensureKey(actor) {
  const registered = await treasuryApi.listSigningKeys(actor.id);
  const active = registered.find((k) => k.actor_id === actor.id && !k.revoked_at);
  let key = await localKey(actor.id);
  if (active) {
    if (key && active.id === (key.previous ?? key).id && isOutdated(key.previous ?? key)) return replaceOutdated(key, actor.id);
    if (key?.id === active.id) return key;
    throw new Error(
      `This browser does not hold ${actor.name}'s signing key. Use the browser that created it, or ask another committee member to revoke it in Security overview.`
    );
  }
  if (!key || isOutdated(key) || registered.some((k) => k.id === key.id)) {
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
  const signature = await signText(key, approvalMessage(expense.id, digest, actor.id, actor.role, log.newest));
  return treasuryApi.signExpense(expense.id, signature, log.newest, actor.id);
}

/** Signed as well: a stolen login alone must not be able to make room for a new key. */
export async function revokeKey(keyId, actor) {
  const own = await ensureKey(actor);
  return treasuryApi.revokeSigningKey(keyId, await signText(own, revocationMessage(keyId, actor.id)), actor.id);
}

/** For the attack tests: a well-formed signature by someone who does not have the approver's key. */
export async function attackWithOwnKey(expense, actor) {
  const key = await createKey();
  const seen = { seq: 1, hash: "0".repeat(64) };
  const message = approvalMessage(expense.id, expense.digest_hash, actor.id, actor.role, seen);
  return {
    sign: async () => treasuryApi.signExpense(expense.id, await signText(key, message), seen, actor.id),
    replaceKey: () => register(key, actor.id),
  };
}

async function verifyWith(algorithm, publicKey, signature, text) {
  const key = await crypto.subtle.importKey("spki", fromBase64(publicKey), algorithm.key, false, ["verify"]);
  return crypto.subtle.verify(algorithm.sign, key, signature, encode(text));
}

async function verifyText(publicKey, signatureHex, text) {
  const signature = fromHex(signatureHex);
  const [classical, postQuantum] = publicKey.split(".");
  if (!postQuantum) return verifyWith(P256, classical, signature, text);
  return (
    (await verifyWith(P384, classical, signature.slice(0, P384_LENGTH), text)) &&
    (await verifyWith(ML_DSA, postQuantum, signature.slice(P384_LENGTH), text))
  );
}

/** Recomputes the digest and checks every signature here, without asking the server for a verdict. */
export async function verifyPayment(expense, keys) {
  const digest = await paymentDigest(expense);
  const signatures = await Promise.all(
    expense.signatures.map(async (sig) => {
      const key = keys.find((k) => k.id === sig.key_id && k.actor_id === sig.signer_id);
      if (!key) return false;
      const message = approvalMessage(expense.id, digest, sig.signer_id, sig.signer_role, sig.log_seq && { seq: sig.log_seq, hash: sig.log_hash });
      return verifyText(key.public_key, sig.signature_hex, message);
    })
  );
  return { digestMatches: digest === expense.digest_hash, signatures };
}
