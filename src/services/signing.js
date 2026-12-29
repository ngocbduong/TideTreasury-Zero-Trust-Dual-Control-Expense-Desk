// Real signatures with the Web Crypto API. Each approver's private key is created in this browser, cannot
// be exported, and never leaves it. The server stores public keys and checks what is sent.

import { treasuryApi } from "./treasuryApi.js";

const CURVE = { name: "ECDSA", namedCurve: "P-256" };
const SIGN = { name: "ECDSA", hash: "SHA-256" };
export const ALGORITHM = "ECDSA-P256-SHA256";

const encode = (text) => new TextEncoder().encode(text);
const toHex = (buffer) => [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
const fromHex = (hex) => Uint8Array.from(hex.match(/../g) ?? [], (pair) => parseInt(pair, 16));
const toBase64 = (buffer) => btoa(String.fromCharCode(...new Uint8Array(buffer)));
const fromBase64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));

async function sha256(text) {
  return toHex(await crypto.subtle.digest("SHA-256", encode(text)));
}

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

export const approvalMessage = (expenseId, digest, signerId, signerRole) =>
  `TideTreasury approval v1\n${expenseId}\n${digest}\n${signerId}\n${signerRole}`;

const enrolmentMessage = (actorId, publicKey) => `TideTreasury key enrolment v1\n${actorId}\n${publicKey}`;

async function signText(privateKey, text) {
  return toHex(await crypto.subtle.sign(SIGN, privateKey, encode(text)));
}

// ── Keys kept in this browser ──

function openStore() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("tidetreasury-signing", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("keys");
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function useStore(mode, action) {
  const db = await openStore();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction("keys", mode);
      const request = action(transaction.objectStore("keys"));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}

/** { privateKey, publicKey (base64), id } or undefined. Structured cloning keeps the key non-extractable. */
export const localKey = (actorId) => useStore("readonly", (store) => store.get(actorId));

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
    await useStore("readwrite", (store) => store.put(key, actor.id));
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
  const signature = await signText(key.privateKey, approvalMessage(expense.id, digest, actor.id, actor.role));
  return treasuryApi.signExpense(expense.id, signature, actor.id);
}

/** For the attack tests: a well-formed signature by someone who does not have the approver's key. */
export async function attackWithOwnKey(expense, actor) {
  const key = await createKey();
  const message = approvalMessage(expense.id, expense.digest_hash, actor.id, actor.role);
  return {
    sign: async () => treasuryApi.signExpense(expense.id, await signText(key.privateKey, message), actor.id),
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
      const message = approvalMessage(expense.id, digest, sig.signer_id, sig.signer_role);
      return crypto.subtle.verify(SIGN, publicKey, fromHex(sig.signature_hex), encode(message));
    })
  );
  return { digestMatches: digest === expense.digest_hash, signatures };
}

const GENESIS_HASH = "GENESIS_BLOCK_TIDETREASURY_V2";
const SHOWN_FIELDS = ["seq_id", "timestamp", "actor_id", "actor_name", "action", "expense_id", "details", "prev_hash", "verified"];

/** Recomputes the audit chain here and checks that the hashed text says what the table shows. */
export async function verifyLedger(entries, payloads) {
  if (entries.length !== payloads.length) return { valid: false, reason: "The number of entries differs. Reload the page." };
  let previous = GENESIS_HASH;
  for (const [i, entry] of entries.entries()) {
    const { payload } = payloads[i];
    const isV2 = entry.entry_hash.startsWith("v2:");
    const hashed = JSON.parse(payload);
    const problem =
      (hashed.seq_id !== i + 1 && "is missing or out of order") ||
      (hashed.prev_hash !== previous && "does not link to the entry before it") ||
      ((isV2 ? "v2:" : "") + (await sha256(payload)) !== entry.entry_hash && "does not match its hash") ||
      (SHOWN_FIELDS.some((f) => f in hashed && hashed[f] !== entry[f]) && "shows different values from those hashed");
    if (problem) return { valid: false, reason: `Entry ${entry.seq_id} ${problem}.` };
    previous = entry.entry_hash;
  }
  return { valid: true, total: entries.length };
}
