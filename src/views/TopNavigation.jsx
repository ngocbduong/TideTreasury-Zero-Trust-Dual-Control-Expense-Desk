import React from "react";
import { useTideCloak } from "@tidecloak/react";
import { ShieldCheckIcon } from "../icons.jsx";

export function TopNavigation({
  allActors,
  committee,
  operators,
  rogueActor,
  currentActor,
  currentActorId,
  onSelectActor,
}) {
  const tideCloak = useTideCloak();
  const { authenticated, isLoading, login, logout, getValueFromToken } = tideCloak || {};

  const tokenName = authenticated
    ? getValueFromToken?.("name") || getValueFromToken?.("preferred_username") || "Tide User"
    : "";

  return (
    <header className="top-nav">
      <div className="brand-section">
        <span className="brand-badge">TideCloak Protected</span>
        <div>
          <h1 className="brand-title">
            <ShieldCheckIcon className="w-5 h-5 text-teal" />
            TideTreasury
          </h1>
          <p className="brand-subtitle">Zero-Trust Dual-Control Expense Desk with Emergent Authority Quorum</p>
        </div>
      </div>

      <div className="nav-actions">
        {/* TideCloak Authentication Connection Pill */}
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "0.4rem",
              fontSize: "0.775rem",
              padding: "0.3rem 0.65rem",
              borderRadius: "9999px",
              backgroundColor: authenticated ? "rgba(16, 185, 129, 0.12)" : "rgba(100, 116, 139, 0.15)",
              color: authenticated ? "var(--emerald-accent)" : "var(--text-secondary)",
              border: `1px solid ${authenticated ? "rgba(16, 185, 129, 0.3)" : "rgba(100, 116, 139, 0.25)"}`,
            }}
          >
            <span
              style={{
                width: "6px",
                height: "6px",
                borderRadius: "50%",
                backgroundColor: authenticated ? "var(--emerald-accent)" : "#94a3b8",
              }}
            />
            {authenticated ? `TideCloak: ${tokenName}` : "TideCloak OIDC (Localhost:8080)"}
          </span>

          {authenticated ? (
            <button className="btn btn-secondary" style={{ padding: "0.35rem 0.75rem", fontSize: "0.75rem" }} onClick={logout}>
              Log out
            </button>
          ) : (
            <button
              className="btn btn-primary"
              style={{ padding: "0.35rem 0.75rem", fontSize: "0.75rem" }}
              onClick={() => login?.()}
              disabled={isLoading}
            >
              {isLoading ? "Connecting..." : "Tide SSO Login"}
            </button>
          )}
        </div>

        {/* Active Identity Switcher */}
        <div className="actor-pill">
          <div className="actor-avatar" style={{ backgroundColor: currentActor.color }}>
            {currentActor.avatar}
          </div>
          <div>
            <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>Current Identity</div>
            <select
              className="actor-select"
              value={currentActorId}
              onChange={(e) => onSelectActor(e.target.value)}
            >
              <optgroup label="Approval Committee (Quorum Keys)">
                {committee.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.title})
                  </option>
                ))}
              </optgroup>
              <optgroup label="Treasury & Operations">
                {operators.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name} ({o.title})
                  </option>
                ))}
              </optgroup>
              <optgroup label="Simulated Insider Threat">
                <option value={rogueActor.id}>
                  {rogueActor.name} ({rogueActor.title})
                </option>
              </optgroup>
            </select>
          </div>
        </div>
      </div>
    </header>
  );
}
