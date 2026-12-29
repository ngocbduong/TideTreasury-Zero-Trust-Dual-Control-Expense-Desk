// The workflow map and the three areas of the app. Page ids are the values of `activePage`.

import { ActivityIcon, BugIcon, FileTextIcon, KeyIcon, PlusIcon, ShieldCheckIcon, UsersIcon } from "./icons.jsx";

export const NAV_SECTIONS = [
  {
    title: "Start here",
    pages: [{ id: "workflow", label: "Workflow map", icon: UsersIcon }],
  },
  {
    title: "Payments",
    pages: [
      { id: "payments_desk", label: "Approvals", icon: ActivityIcon },
      { id: "payments_matrix", label: "Approval matrix", icon: KeyIcon },
      { id: "payments_new", label: "New request", icon: PlusIcon },
      { id: "payments_draft", label: "AI invoice draft", icon: FileTextIcon },
    ],
  },
  {
    title: "Audit",
    pages: [
      { id: "audit_planning", label: "Planning", step: 1 },
      { id: "audit_cycles", label: "Cycle testing", step: 2 },
      { id: "audit_ledger", label: "Journal anomalies", step: 3 },
      { id: "audit_sampling", label: "Sampling", step: 4 },
      { id: "audit_vouching", label: "Invoice vouching", step: 5 },
      { id: "audit_access", label: "User access", step: 6 },
      { id: "audit_trail", label: "Audit trail", icon: FileTextIcon },
    ],
  },
  {
    title: "Security",
    pages: [
      { id: "security_overview", label: "Overview", icon: ShieldCheckIcon },
      { id: "security_attacks", label: "Attack tests", icon: BugIcon },
    ],
  },
];
