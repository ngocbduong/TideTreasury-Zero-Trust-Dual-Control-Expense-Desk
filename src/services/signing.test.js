// Run with: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { continueLog, verifyLedger } from "./auditLog.js";
import { approvalMessage, paymentDigest, revocationMessage } from "./signing.js";

const vectors = JSON.parse(readFileSync(new URL("../../backend/tests/signing_vectors.json", import.meta.url), "utf8"));

test("browser and server hash and sign the same bytes", async () => {
  for (const { expense, digest, message, message_v2, log_seq, log_hash } of vectors) {
    assert.equal(await paymentDigest(expense), digest);
    assert.equal(approvalMessage(expense.id, digest, "approver-cfo", "CFO"), message);
    assert.equal(approvalMessage(expense.id, digest, "approver-cfo", "CFO", { seq: log_seq, hash: log_hash }), message_v2);
  }
});

test("a revocation is signed over the same bytes as on the server", () => {
  assert.equal(revocationMessage("P256-1", "approver-cco"), "TideTreasury key revocation v1\nP256-1\napprover-cco");
});

async function chain(length, text = "d") {
  const entries = [];
  const payloads = [];
  let prev = "GENESIS_BLOCK_TIDETREASURY_V2";
  for (let i = 1; i <= length; i++) {
    const fields = { seq_id: i, timestamp: "t", actor_id: "a", actor_name: "A", action: "X", expense_id: null, details: `${text}${i}`, prev_hash: prev, verified: true };
    const payload = JSON.stringify(fields);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(payload));
    prev = `v2:${Buffer.from(digest).toString("hex")}`;
    entries.push({ ...fields, entry_hash: prev });
    payloads.push({ payload, entry_hash: prev });
  }
  return [entries, payloads];
}

test("the audit chain is accepted only when nothing was changed or removed", async () => {
  const [entries, payloads] = await chain(3);
  assert.equal((await verifyLedger(entries, payloads)).valid, true);

  const edited = entries.map((e, i) => (i === 1 ? { ...e, details: "changed" } : e));
  assert.equal((await verifyLedger(edited, payloads)).valid, false);
  const rewritten = payloads.map((p, i) => (i === 1 ? { ...p, payload: p.payload.replace("d2", "changed") } : p));
  assert.equal((await verifyLedger(edited, rewritten)).valid, false);
  const without = (list) => list.filter((_, i) => i !== 1);
  assert.equal((await verifyLedger(without(entries), without(payloads))).valid, false);
});

test("an old entry with infinity can still be checked", async () => {
  const payload = '{"details":"d","limit":Infinity,"prev_hash":"GENESIS_BLOCK_TIDETREASURY_V2","seq_id":1}';
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(payload));
  const entry_hash = `v2:${Buffer.from(digest).toString("hex")}`;
  const entry = { seq_id: 1, details: "d", prev_hash: "GENESIS_BLOCK_TIDETREASURY_V2", entry_hash };
  assert.equal((await verifyLedger([entry], [{ payload, entry_hash }])).valid, true);
});

test("this browser notices a log that is not the one it saw before", async () => {
  const [, payloads] = await chain(5);
  const first = await continueLog(payloads.slice(0, 3), undefined);
  assert.deepEqual(first, { valid: true, newest: { seq: 3, hash: payloads[2].entry_hash } });
  const seen = first.newest;
  assert.equal((await continueLog(payloads.slice(2), seen)).newest.seq, 5);
  assert.equal((await continueLog(payloads.slice(2, 3), seen)).valid, true); // nothing new

  // Shortened: the server has nothing from entry 3 on
  assert.equal((await continueLog([], seen)).valid, false);
  // Rewritten: a valid chain, but another one
  const [, other] = await chain(5, "other");
  assert.equal((await continueLog(other, undefined)).valid, true);
  assert.equal((await continueLog(other.slice(2), seen)).valid, false);
  // Hidden, or not linked
  assert.equal((await continueLog([payloads[2], payloads[4]], seen)).valid, false);
  assert.equal((await continueLog([payloads[2], other[3]], seen)).valid, false);
  assert.equal((await continueLog(payloads.slice(1), undefined)).valid, false);
});
