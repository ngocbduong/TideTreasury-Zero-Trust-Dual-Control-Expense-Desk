import React from "react";
import { ActivityIcon, PlusIcon, BugIcon, FileTextIcon } from "../icons.jsx";

export function TabNavigation({ activeTab, onSelectTab, expenseCount, auditCount }) {
  return (
    <div className="tabs-header">
      <button
        className={`tab-btn ${activeTab === "desk" ? "active" : ""}`}
        onClick={() => onSelectTab("desk")}
      >
        <ActivityIcon className="w-4 h-4" />
        Expense Desk & Approvals
        <span className="tab-count">{expenseCount}</span>
      </button>

      <button
        className={`tab-btn ${activeTab === "new_expense" ? "active" : ""}`}
        onClick={() => onSelectTab("new_expense")}
      >
        <PlusIcon className="w-4 h-4" />
        Submit Expense Requisition
      </button>

      <button
        className={`tab-btn ${activeTab === "exploit_sandbox" ? "active" : ""}`}
        onClick={() => onSelectTab("exploit_sandbox")}
      >
        <BugIcon className="w-4 h-4" />
        Red-Team Exploit Sandbox
        <span className="tab-count" style={{ color: "var(--rose-accent)" }}>
          5 Vectors (Real Case Study)
        </span>
      </button>

      <button
        className={`tab-btn ${activeTab === "audit_log" ? "active" : ""}`}
        onClick={() => onSelectTab("audit_log")}
      >
        <FileTextIcon className="w-4 h-4" />
        Tamper-Evident Audit Ledger
        <span className="tab-count">{auditCount}</span>
      </button>
    </div>
  );
}
