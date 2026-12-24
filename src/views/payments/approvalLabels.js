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

export function tierFor(requiredQuorum) {
  if (requiredQuorum >= 3) return { label: "Tier 3 · 3 signatures", badgeClass: "badge-doa-t3" };
  if (requiredQuorum === 2) return { label: "Tier 2 · 2 signatures", badgeClass: "badge-doa-t2" };
  return { label: "Tier 1 · 1 signature", badgeClass: "badge-doa-t1" };
}

export function formatMoney(amount, currency) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency, minimumFractionDigits: 0 }).format(amount);
}
