// Application shell: header, section navigation and the active page

import React, { useEffect, useState } from "react";
import { useAuditScanner } from "./controllers/useAuditScanner.js";
import { isOpen, useExpenseDesk } from "./controllers/useExpenseDesk.js";
import { CheckCircleIcon, ShieldAlertIcon } from "./icons.jsx";
import { PageHeader } from "./views/PageHeader.jsx";
import { Sidebar } from "./views/Sidebar.jsx";
import { TopNavigation } from "./views/TopNavigation.jsx";
import { WorkflowPage } from "./views/WorkflowPage.jsx";
import { AccessPage } from "./views/audit/AccessPage.jsx";
import { AuditTrailPage } from "./views/audit/AuditTrailPage.jsx";
import { CyclesPage } from "./views/audit/CyclesPage.jsx";
import { LedgerPage } from "./views/audit/LedgerPage.jsx";
import { PlanningPage } from "./views/audit/PlanningPage.jsx";
import { SamplingPage } from "./views/audit/SamplingPage.jsx";
import { VouchingPage } from "./views/audit/VouchingPage.jsx";
import { AgentDraftPage } from "./views/payments/AgentDraftPage.jsx";
import { ApprovalMatrixPage } from "./views/payments/ApprovalMatrixPage.jsx";
import { ExpenseDeskView } from "./views/payments/ExpenseDeskView.jsx";
import { MetricCards } from "./views/payments/MetricCards.jsx";
import { SubmitRequisitionView } from "./views/payments/SubmitRequisitionView.jsx";
import { ExploitSandboxView } from "./views/security/ExploitSandboxView.jsx";
import { SecurityOverviewPage } from "./views/security/SecurityOverviewPage.jsx";

export default function App({ signedInId, onSignOut }) {
  const desk = useExpenseDesk(signedInId);
  const { currentActor, currentActorId, expenses, ledger, activePage, setActivePage, notification, actions } = desk;
  // Lives here so that audit results survive moving between pages
  const scanner = useAuditScanner(currentActorId);
  const [engineerMode, setEngineerMode] = useState(false);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [activePage]);

  const audit = { scanner, canAudit: desk.isCommittee, engineerMode, onToggleEngineerMode: setEngineerMode };

  const pages = {
    workflow: () => <WorkflowPage onNavigate={setActivePage} />,
    payments_desk: () => (
      <>
        <PageHeader title="Approvals" description="Payment requests and who still needs to sign them." />
        <MetricCards metrics={desk.metrics} />
        <ExpenseDeskView
          expenses={expenses}
          committee={desk.committee}
          currentActor={currentActor}
          onOpenRoute={actions.openRoute}
          loading={desk.loading || Boolean(desk.loadError)}
          busy={desk.busy}
          onSignExpense={actions.signExpense}
          onRejectExpense={actions.rejectExpense}
          onLoadDemo={signedInId ? null : actions.loadDemoExpenses}
        />
      </>
    ),
    payments_matrix: () => (
      <ApprovalMatrixPage
        people={[...desk.committee, ...desk.operators, desk.rogueActor]}
        committee={desk.committee}
        currentActor={currentActor}
        expenses={expenses}
        selectedId={desk.selectedExpenseId}
        loading={desk.loading}
        disabled={desk.busy || desk.loading || Boolean(desk.loadError)}
        onSelect={desk.setSelectedExpenseId}
        onSwitchActor={signedInId ? null : desk.setCurrentActorId}
        onSign={actions.signExpense}
        onReject={actions.rejectExpense}
        onPreviewQuorum={actions.previewQuorum}
      />
    ),
    payments_new: () => (
      <SubmitRequisitionView
        busy={desk.busy}
        onPreviewQuorum={actions.previewQuorum}
        onSubmit={actions.createExpense}
        onCancel={() => setActivePage("payments_desk")}
      />
    ),
    // Keyed by identity: drafts are private, so nothing may survive a switch
    payments_draft: () => (
      <AgentDraftPage key={currentActorId} actorId={currentActorId} notify={actions.notify} onSubmitted={actions.openRoute} />
    ),
    audit_planning: () => <PlanningPage audit={audit} />,
    audit_cycles: () => <CyclesPage audit={audit} />,
    audit_ledger: () => <LedgerPage audit={audit} />,
    audit_sampling: () => <SamplingPage audit={audit} onNavigate={setActivePage} />,
    audit_vouching: () => <VouchingPage audit={audit} />,
    audit_access: () => <AccessPage audit={audit} />,
    audit_trail: () => (
      <AuditTrailPage actorId={currentActorId} entries={ledger} integrity={desk.integrity} onExport={actions.exportEvidence} />
    ),
    security_overview: () => (
      <SecurityOverviewPage
        health={desk.health}
        ledger={ledger}
        currentActor={currentActor}
        canRevoke={desk.isCommittee}
        notify={actions.notify}
      />
    ),
    security_attacks: () => (
      <ExploitSandboxView available={!signedInId} exploitResults={desk.exploitResults} busy={desk.busy} onRunExploit={actions.runExploit} />
    ),
  };

  return (
    <div className="app-container">
      <TopNavigation
        committee={desk.committee}
        operators={desk.operators}
        rogueActor={desk.rogueActor}
        currentActor={currentActor}
        currentActorId={currentActorId}
        onSelectActor={desk.setCurrentActorId}
        onSignOut={onSignOut}
      />

      <div className="app-body">
        <Sidebar
          activePage={activePage}
          onNavigate={setActivePage}
          counts={{ payments_desk: expenses.filter(isOpen).length, audit_trail: ledger?.length }}
        />

        <main className="main-content">
          {desk.loadError && (
            <div className="result-box blocked" role="alert">
              <ShieldAlertIcon className="w-5 h-5" />
              <div>{desk.loadError}</div>
              <button className="btn btn-secondary" onClick={actions.refresh}>Try again</button>
            </div>
          )}
          {desk.seenLog?.valid === false && (
            <div className="result-box blocked" role="alert">
              <ShieldAlertIcon className="w-5 h-5" />
              <div>
                <strong>The audit log is not the one this browser saw before.</strong> {desk.seenLog.reason} Nothing can be
                signed here. Compare with the other approvers before you go on.
              </div>
              <button className="btn btn-secondary" onClick={actions.acceptNewLog} disabled={desk.busy}>
                The database was replaced on purpose
              </button>
            </div>
          )}
          {pages[activePage]()}
        </main>
      </div>

      {notification && (
        <div className={`result-box toast ${notification.type === "error" ? "blocked" : "success"}`} role="status">
          {notification.type === "success" ? (
            <CheckCircleIcon className="w-5 h-5" />
          ) : (
            <ShieldAlertIcon className="w-5 h-5" />
          )}
          <div>{notification.message}</div>
        </div>
      )}
    </div>
  );
}
