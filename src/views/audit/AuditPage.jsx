import React from "react";
import { LockIcon, ShieldAlertIcon } from "../../icons.jsx";
import { PageHeader } from "../PageHeader.jsx";

/**
 * Common frame of every audit step: access check, title, technical-details switch and errors.
 * `children` is a function, called only once there is a report to show.
 */
export function AuditPage({ title, description, audit, showResults, emptyText, input, children: renderResults }) {
  const { scanner, canAudit, engineerMode, onToggleEngineerMode } = audit;
  if (!canAudit) {
    return (
      <>
        <PageHeader title={title} description={description} />
        <div className="notice-amber">
          <LockIcon className="w-4 h-4" />
          <span>Audit functions are reserved for committee members. Switch identity to continue.</span>
        </div>
      </>
    );
  }
  return (
    <>
      <PageHeader title={title} description={description}>
        <label className="toggle">
          <input type="checkbox" checked={engineerMode} onChange={(e) => onToggleEngineerMode(e.target.checked)} />
          Technical details
        </label>
      </PageHeader>
      {input && <section className="card page-section">{input}</section>}
      {scanner.error && (
        <div className="result-box blocked" role="alert">
          <ShieldAlertIcon className="w-5 h-5" />
          <div>{scanner.error}</div>
        </div>
      )}
      {showResults ? (
        <section className="card page-section">{renderResults()}</section>
      ) : (
        <p className="empty-hint">{emptyText}</p>
      )}
    </>
  );
}
