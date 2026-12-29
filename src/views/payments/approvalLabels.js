// Display names only. Which signatures a payment needs is decided by the server.

const ROLE_TITLES = {
  CEO: "CEO",
  CFO: "CFO",
  CCO: "CCO",
  AUDITOR: "Lead Auditor",
};

const SEAT_NAMES = { CFO: "Finance", CCO: "Compliance", CEO: "Executive" };

export function seatLabel(roles) {
  if (roles.length === Object.keys(ROLE_TITLES).length) {
    return { name: "Single approval", who: "Any committee member" };
  }
  return { name: SEAT_NAMES[roles[0]], who: roles.map((r) => ROLE_TITLES[r]).join(" or ") };
}

/** Seats without a signature, with the people who could fill them. The server still decides on every signature. */
export function openSeats(expense, committee) {
  const signed = new Set(expense.signatures.map((s) => s.signer_id));
  return expense.approval.seats
    .filter((seat) => !seat.signed_by)
    .map((seat) => ({
      seat,
      people: committee.filter((p) => seat.roles.includes(p.role) && p.id !== expense.requester_id && !signed.has(p.id)),
    }));
}

/** Who read the invoice. `prepared_by` holds the model name, or a marker when no AI was involved. */
export function readerLabel(preparedBy) {
  if (preparedBy.startsWith("e-invoice")) return { who: "E-invoice data", badge: "Filled from an e-invoice" };
  if (preparedBy.startsWith("rule-based")) return { who: "Fixed rules", badge: "Drafted by fixed rules" };
  return { who: "AI agent", badge: "Drafted by AI" };
}

const CLOSED_LABELS = { DISBURSED: "Paid", REJECTED: "Rejected", BLOCKED: "Blocked" };

/** Who the request is waiting for now: the first open seat. */
export function pendingLabel(expense, committee) {
  if (CLOSED_LABELS[expense.status]) return CLOSED_LABELS[expense.status];
  const [next] = openSeats(expense, committee);
  if (!next) return "Release";
  if (next.people.length === 0) return `Nobody: the requester holds the only ${next.seat.roles.join(" / ")} key`;
  if (next.people.length > 2) return seatLabel(next.seat.roles).who;
  return next.people.map((p) => `${p.name} (${p.role})`).join(" or ");
}

export function tierFor(requiredQuorum) {
  if (requiredQuorum >= 3) return { label: "Tier 3 · 3 signatures", badgeClass: "badge-doa-t3" };
  if (requiredQuorum === 2) return { label: "Tier 2 · 2 signatures", badgeClass: "badge-doa-t2" };
  return { label: "Tier 1 · 1 signature", badgeClass: "badge-doa-t1" };
}

export function formatMoney(amount, currency) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency, minimumFractionDigits: 0 }).format(amount);
}
