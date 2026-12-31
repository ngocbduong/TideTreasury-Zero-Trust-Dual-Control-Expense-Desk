// Checks the audit log in this browser, and remembers how far it has seen it.
//
// The server and its database can be replaced together by whoever runs them. What approvers' browsers remember, and
// what they sign, cannot. So a log that was shortened or rewritten no longer fits, whatever the server says about it.

import { useStore } from "./browserStore.js";
import { sessionKind } from "./session.js";
import { sha256 } from "./sha256.js";
import { treasuryApi } from "./treasuryApi.js";

const GENESIS_HASH = "GENESIS_BLOCK_TIDETREASURY_V2";
const SHOWN_FIELDS = ["seq_id", "timestamp", "actor_id", "actor_name", "action", "expense_id", "details", "prev_hash", "verified"];

/** Entries of older versions may contain infinity, which Python writes but JSON does not have. */
function parsePayload(payload) {
  try {
    return JSON.parse(payload);
  } catch {
    return JSON.parse(payload.replace(/:(-?Infinity|NaN)(?=[,}])/g, ":null"));
  }
}

/** Recomputes the audit chain here and checks that the hashed text says what the table shows. */
export async function verifyLedger(entries, payloads) {
  if (entries.length !== payloads.length) return { valid: false, reason: "The number of entries differs. Reload the page." };
  let previous = GENESIS_HASH;
  for (const [i, entry] of entries.entries()) {
    const { payload } = payloads[i];
    const isV2 = entry.entry_hash.startsWith("v2:");
    const hashed = parsePayload(payload);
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

/**
 * `payloads` start with the entry in `seen`, or with the first entry when nothing was seen yet.
 * Returns the newest entry as `newest`: { seq, hash }, or null for an empty log.
 */
export async function continueLog(payloads, seen) {
  const changed = (seq) => ({ valid: false, reason: `Entry ${seq}, which this browser has seen, is missing or different.` });
  if (seen && payloads.length === 0) return changed(seen.seq);
  let newest = null;
  for (const { payload, entry_hash: hash } of payloads) {
    const entry = parsePayload(payload);
    if ((hash.startsWith("v2:") ? "v2:" : "") + (await sha256(payload)) !== hash) {
      return { valid: false, reason: `Entry ${entry.seq_id} does not match its hash.` };
    }
    if (!newest && seen) {
      if (entry.seq_id !== seen.seq || hash !== seen.hash) return changed(seen.seq);
    } else if (entry.seq_id !== (newest?.seq ?? 0) + 1 || entry.prev_hash !== (newest?.hash ?? GENESIS_HASH)) {
      return { valid: false, reason: `Entry ${entry.seq_id} does not link to the entry before it.` };
    }
    newest = { seq: entry.seq_id, hash };
  }
  return { valid: true, newest };
}

/** Compares the server's log with what this browser saw last time. Only committee members may read it. */
export async function checkLog(actorId) {
  const kind = sessionKind(); // demo and real sign-in use different databases
  const seen = await useStore("log", "readonly", (store) => store.get(kind));
  const result = await continueLog(await treasuryApi.listLedgerPayloads(actorId, seen?.seq), seen);
  if (result.valid && result.newest) await useStore("log", "readwrite", (store) => store.put(result.newest, kind));
  return result;
}

/** After the database was replaced on purpose. */
export const forgetLog = () => useStore("log", "readwrite", (store) => store.delete(sessionKind()));
