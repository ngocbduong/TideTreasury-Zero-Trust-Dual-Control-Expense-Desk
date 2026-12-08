import React from "react";
import { ActivityIcon, PlusIcon, BugIcon, FileTextIcon, ShieldAlertIcon } from "../icons.jsx";

export function TabNavigation({
  activeTab,
  onSelectTab,
  expenseCount,
  auditCount,
  engineerMode,
  onToggleEngineerMode,
}) {
  return (
    <div className="tabs-header" style={{ justifyContent: "space-between", alignItems: "center", flexWrap: "wrap" }}>
      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
        <button
          className={`tab-btn ${activeTab === "desk" ? "active" : ""}`}
          onClick={() => onSelectTab("desk")}
        >
          <ActivityIcon className="w-4 h-4" />
          Approvals Desk
          <span className="tab-count">{expenseCount}</span>
        </button>

        <button
          className={`tab-btn ${activeTab === "new_expense" ? "active" : ""}`}
          onClick={() => onSelectTab("new_expense")}
        >
          <PlusIcon className="w-4 h-4" />
          New Payment Request
        </button>

        <button
          className={`tab-btn ${activeTab === "auditor_workspace" ? "active" : ""}`}
          onClick={() => onSelectTab("auditor_workspace")}
        >
          <ShieldAlertIcon className="w-4 h-4" />
          Auditor Workspace (SAP/ERP)
        </button>

        <button
          className={`tab-btn ${activeTab === "audit_log" ? "active" : ""}`}
          onClick={() => onSelectTab("audit_log")}
        >
          <FileTextIcon className="w-4 h-4" />
          Audit Trail
          <span className="tab-count">{auditCount}</span>
        </button>

        {engineerMode && (
          <button
            className={`tab-btn ${activeTab === "exploit_sandbox" ? "active" : ""}`}
            onClick={() => onSelectTab("exploit_sandbox")}
          >
            <BugIcon className="w-4 h-4" />
            Red-Team Sandbox
            <span className="tab-count" style={{ color: "var(--rose-accent)" }}>
              5 Vectors
            </span>
          </button>
        )}
      </div>

      <label
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: "6px",
          fontSize: "0.82rem",
          cursor: "pointer",
          padding: "4px 10px",
          borderRadius: "999px",
          border: "1px solid var(--border-color)",
          opacity: 0.9,
        }}
        title="Show technical hashes, HBOS sub-scores, and Red-Team Sandbox"
      >
        <input
          type="checkbox"
          checked={engineerMode}
          onChange={(e) => onToggleEngineerMode(e.target.checked)}
        />
        Engineer View
      </label>
    </div>
  );
}
