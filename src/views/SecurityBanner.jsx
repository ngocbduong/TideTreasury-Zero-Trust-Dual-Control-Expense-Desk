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
            AegisDesk replaces god-mode credentials with TideCloak threshold cryptography: disbursements over $5,000 require
            a strict 2-of-3 quorum, the requester cannot approve their own claim, and admins cannot self-escalate to bypass committee rules.
          </p>
        </div>
      </div>
    </section>
  );
}
