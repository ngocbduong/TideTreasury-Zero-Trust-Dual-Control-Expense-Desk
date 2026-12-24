import React from "react";
import { DollarSignIcon, UsersIcon, KeyIcon } from "../../icons.jsx";

export function MetricCards({ metrics }) {
  const {
    totalDisbursed,
    disbursedCount,
    pendingVolume,
    pendingCount,
    totalClaimsCount,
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
          {formattedPendingVolume}
        </div>
        <div className="metric-subtext">
          {pendingCount} claims awaiting signatures
        </div>
      </div>

      <div className="metric-card">
        <div className="metric-header">
          <span>Required Quorum</span>
          <KeyIcon className="w-4 h-4 text-muted" />
        </div>
        <div className="metric-value">
          2 or 3 of 4
        </div>
        <div className="metric-subtext">
          3 keys above $100k or for VIP requests
        </div>
      </div>
    </div>
  );
}
