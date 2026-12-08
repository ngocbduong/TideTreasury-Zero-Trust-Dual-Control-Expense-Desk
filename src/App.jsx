// Main Application View orchestrating MVC components

import React, { useState } from "react";
import { useExpenseDesk } from "./controllers/useExpenseDesk.js";
import { TopNavigation } from "./views/TopNavigation.jsx";
import { SecurityBanner } from "./views/SecurityBanner.jsx";
import { MetricCards } from "./views/MetricCards.jsx";
import { TabNavigation } from "./views/TabNavigation.jsx";
import { ExpenseDeskView } from "./views/ExpenseDeskView.jsx";
import { SubmitRequisitionView } from "./views/SubmitRequisitionView.jsx";
import { ExploitSandboxView } from "./views/ExploitSandboxView.jsx";
import { AuditLedgerView } from "./views/AuditLedgerView.jsx";
import { AuditorWorkspaceView } from "./views/AuditorWorkspaceView.jsx";
import { CheckCircleIcon, ShieldAlertIcon } from "./icons.jsx";

export default function App() {
  const [engineerMode, setEngineerMode] = useState(false);
  const {
    state,
    allActors,
    currentActor,
    currentActorId,
    setCurrentActorId,
    isApprover,
    activeTab,
    setActiveTab,
    notification,
    exploitResults,
    metrics,
    actions,
  } = useExpenseDesk();

  return (
    <div className="app-container">
      {/* Top Header & Identity Switcher */}
      <TopNavigation
        allActors={allActors}
        committee={state.committee}
        operators={state.operators}
        rogueActor={state.rogueActor}
        currentActor={currentActor}
        currentActorId={currentActorId}
        onSelectActor={setCurrentActorId}
      />

      {/* Main Workspace */}
      <main className="main-content">
        {/* Toast Notifications */}
        {notification && (
          <div
            className={`result-box ${notification.type === "error" ? "blocked" : ""}`}
            style={{
              backgroundColor: notification.type === "success" ? "var(--emerald-bg)" : undefined,
              borderColor: notification.type === "success" ? "rgba(16, 185, 129, 0.4)" : undefined,
              color: notification.type === "success" ? "var(--emerald-accent)" : undefined,
            }}
          >
            {notification.type === "success" ? (
              <CheckCircleIcon className="w-5 h-5" />
            ) : (
              <ShieldAlertIcon className="w-5 h-5" />
            )}
            <div>{notification.message}</div>
          </div>
        )}

        {/* Security Concept Banner */}
        <SecurityBanner />

        {/* High-Level Financial Metrics */}
        <MetricCards metrics={metrics} />

        {/* Navigation Tabs */}
        <TabNavigation
          activeTab={activeTab}
          onSelectTab={setActiveTab}
          expenseCount={state.expenses.length}
          auditCount={state.auditLogs.length}
          engineerMode={engineerMode}
          onToggleEngineerMode={(next) => {
            setEngineerMode(next);
            if (!next && activeTab === "exploit_sandbox") setActiveTab("desk");
          }}
        />

        {/* Dynamic View Rendering */}
        {activeTab === "desk" && (
          <ExpenseDeskView
            expenses={state.expenses}
            policy={state.policy}
            committee={state.committee}
            currentActor={currentActor}
            isApprover={isApprover}
            onSignExpense={actions.signExpense}
          />
        )}

        {activeTab === "new_expense" && (
          <SubmitRequisitionView
            policy={state.policy}
            onSubmit={actions.createExpense}
            onCancel={() => setActiveTab("desk")}
          />
        )}

        {activeTab === "exploit_sandbox" && (
          <ExploitSandboxView
            exploitResults={exploitResults}
            onRunExploit={actions.runExploit}
          />
        )}

        {activeTab === "auditor_workspace" && (
          <AuditorWorkspaceView
            currentActorId={currentActorId}
            engineerMode={engineerMode}
          />
        )}

        {activeTab === "audit_log" && (
          <AuditLedgerView auditLogs={state.auditLogs} />
        )}
      </main>
    </div>
  );
}
