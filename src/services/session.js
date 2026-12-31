// How API calls identify the user: demo tokens, or a TideCloak session once one is set.

const ACTOR_TOKENS = {
  "approver-ceo": "token-ceo",
  "approver-cfo": "token-cfo",
  "approver-cco": "token-cco",
  "approver-auditor": "token-auditor",
  "requester-alice": "token-alice",
  "requester-james": "token-james",
  "admin-rogue": "token-rogue",
};

let tideSession = null;

/** `iam` is TideCloak's IAMService. Its fetch adds a DPoP proof to every request. */
export function startTideSession(iam) {
  tideSession = iam;
}

export const sessionKind = () => (tideSession ? "tidecloak" : "demo");

/** With TideCloak the token decides who is calling, and `actorId` has no effect. */
export async function authorizedFetch(path, { actorId, ...options }) {
  if (!tideSession) {
    return fetch(path, withToken(options, ACTOR_TOKENS[actorId] ?? ""));
  }
  try {
    await tideSession.updateToken();
  } catch {
    throw new Error("Your sign-in has ended. Sign out and sign in again.");
  }
  return tideSession.fetch(path, withToken(options, tideSession.getToken()));
}

function withToken(options, token) {
  return { ...options, headers: { ...options.headers, Authorization: `Bearer ${token}` } };
}
