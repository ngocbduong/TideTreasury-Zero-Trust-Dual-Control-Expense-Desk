import React from "react";
import { ShieldCheckIcon } from "../icons.jsx";

export function TopNavigation({
  committee,
  operators,
  rogueActor,
  currentActor,
  currentActorId,
  onSelectActor,
  onSignOut,
}) {
  return (
    <header className="top-nav">
      <div className="brand-section">
        <div>
          <h1 className="brand-title">
            <ShieldCheckIcon className="w-5 h-5 text-teal" />
            TideTreasury
          </h1>
          <p className="brand-subtitle">Dual-control expense desk</p>
        </div>
      </div>

      <div className="nav-actions">
        {/* Active Identity Switcher */}
        <div className="actor-pill">
          <div className="actor-avatar" style={{ backgroundColor: currentActor.color }}>
            {currentActor.avatar}
          </div>
          <div>
            <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>{onSignOut ? "Signed in with TideCloak" : "Demo identity"}</div>
            {onSignOut ? (
              <strong>{currentActor.name} ({currentActor.title})</strong>
            ) : (
              <select
                className="actor-select"
                value={currentActorId}
                onChange={(e) => onSelectActor(e.target.value)}
              >
                <optgroup label="Approval committee">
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
            )}
          </div>
        </div>
        {onSignOut && <button className="btn btn-secondary" onClick={onSignOut}>Sign out</button>}
      </div>
    </header>
  );
}
