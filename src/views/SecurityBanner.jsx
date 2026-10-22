import React from "react";
import { LockIcon } from "../icons.jsx";

export function SecurityBanner() {
  return (
    <section className="security-banner">
      <div className="security-banner-info">
        <LockIcon
          className="w-8 h-8"
          style={{ color: "var(--teal-tide)", flexShrink: 0, marginTop: "0.2rem" }}
        />
        <div className="security-banner-text">
          <h3>Emergent Authority Dual-Control Enforcement</h3>
          <p>
            In high-stakes corporate finance, traditional superadmin privileges are a catastrophic single point of failure.
            TideTreasury replaces god-mode credentials with TideCloak threshold cryptography: disbursements require
            strict multi-signature quorums, requesters cannot approve their own claims, and admins cannot self-escalate to bypass committee rules.
          </p>
        </div>
      </div>
    </section>
  );
}
