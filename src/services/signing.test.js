// Run with: npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { approvalMessage, paymentDigest, verifyLedger } from "./signing.js";

const vectors = JSON.parse(readFileSync(new URL("../../backend/tests/signing_vectors.json", import.meta.url), "utf8"));

test("browser and server hash and sign the same bytes", async () => {
  for (const { expense, digest, message } of vectors) {
    assert.equal(await paymentDigest(expense), digest);
    assert.equal(approvalMessage(expense.id, digest, "approver-cfo", "CFO"), message);
  }
});

async function chain(length) {
  const entries = [];
  const payloads = [];
  let prev = "GENESIS_BLOCK_TIDETREASURY_V2";
  for (let i = 1; i <= length; i++) {
    const fields = { seq_id: i, timestamp: "t", actor_id: "a", actor_name: "A", action: "X", expense_id: null, details: `d${i}`, prev_hash: prev, verified: true };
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
