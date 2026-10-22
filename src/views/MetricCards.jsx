import React from "react";
import { DollarSignIcon, UsersIcon, KeyIcon, BugIcon } from "../icons.jsx";

export function MetricCards({ metrics }) {
  const {
    totalDisbursed,
    disbursedCount,
    pendingVolume,
    pendingCount,
    totalClaimsCount,
    blockedCount,
    requiredQuorum,
  } = metrics;

  const formattedPendingVolume =
    pendingVolume >= 1000000
      ? `$${(pendingVolume / 1000000).toFixed(2)}M`
      : `$${(pendingVolume / 1000).toFixed(0)}k`;

  return (
    <div className="metrics-grid">
      <div className="metric-card">
        <div className="metric-header">
          <span>Total Disbursed</span>
          <DollarSignIcon className="w-4 h-4 text-muted" />
        </div>
        <div className="metric-value" style={{ color: "var(--emerald-accent)" }}>
          ${totalDisbursed.toLocaleString()}
        </div>
        <div className="metric-subtext">
          {disbursedCount} of {totalClaimsCount} claims verified & released
        </div>
      </div>

      <div className="metric-card">
        <div className="metric-header">
          <span>Pending Quorum</span>
          <UsersIcon className="w-4 h-4 text-muted" />
        </div>
        <div className="metric-value" style={{ color: "var(--amber-accent)" }}>
          {pendingCount} Claims ({formattedPendingVolume})
        </div>
        <div className="metric-subtext">
          Awaiting 2nd independent committee signature
        </div>
      </div>

      <div className="metric-card">
        <div className="metric-header">
          <span>Required Quorum</span>
          <KeyIcon className="w-4 h-4 text-muted" />
        </div>
        <div className="metric-value" style={{ fontSize: "1.2rem", lineHeight: "1.4" }}>
          {requiredQuorum}
        </div>
        <div className="metric-subtext">
          CEO + CFO + CCO + Auditor (3 keys for VIP &gt;$1M)
        </div>
      </div>

      <div className="metric-card">
        <div className="metric-header">
          <span>Exploits Intercepted</span>
          <BugIcon className="w-4 h-4 text-muted" />
        </div>
        <div
          className="metric-value"
          style={{ color: blockedCount > 0 ? "var(--rose-accent)" : "var(--text-primary)" }}
        >
          {blockedCount}
        </div>
        <div className="metric-subtext">Self-escalation & override attacks blocked</div>
      </div>
    </div>
  );
}
