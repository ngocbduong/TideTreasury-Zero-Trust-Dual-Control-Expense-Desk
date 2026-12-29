import React from "react";
import {
  ActivityIcon,
  BugIcon,
  CheckCircleIcon,
  DatabaseIcon,
  DollarSignIcon,
  FileTextIcon,
  KeyIcon,
  LockIcon,
  PlusIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  UsersIcon,
  XCircleIcon,
} from "../icons.jsx";
import { PageHeader } from "./PageHeader.jsx";

const NODE = { width: 150, height: 96 };

// x, y are node centres in the 1120 x 900 drawing. `page` is the screen a click opens.
const NODES = [
  { id: "request", x: 105, y: 112, label: "Create request", icon: PlusIcon, page: "payments_new", tone: "teal" },
  { id: "draft", x: 105, y: 222, label: "AI invoice draft", icon: FileTextIcon, page: "payments_draft", tone: "blue" },
  { id: "paid", x: 1005, y: 150, label: "Paid", icon: DollarSignIcon, page: "payments_desk", tone: "green" },

  { id: "planning", x: 105, y: 480, label: "Planning", step: 1, icon: ActivityIcon, page: "audit_planning", tone: "blue" },
  { id: "cycles", x: 340, y: 370, label: "Cycle testing", step: 2, icon: CheckCircleIcon, page: "audit_cycles", tone: "blue" },
  { id: "ledger", x: 340, y: 480, label: "Anomalies", step: 3, icon: ShieldAlertIcon, page: "audit_ledger", tone: "blue" },
  { id: "sampling", x: 550, y: 480, label: "Sampling", step: 4, icon: DatabaseIcon, page: "audit_sampling", tone: "blue" },
  { id: "vouching", x: 760, y: 480, label: "Vouching", step: 5, icon: FileTextIcon, page: "audit_vouching", tone: "blue" },
  { id: "access", x: 340, y: 590, label: "User access", step: 6, icon: UsersIcon, page: "audit_access", tone: "blue" },
  { id: "trail", x: 1005, y: 480, label: "Audit trail", icon: LockIcon, page: "audit_trail", tone: "green" },

  { id: "attack", x: 105, y: 790, label: "Attack tests", icon: BugIcon, page: "security_attacks", tone: "red" },
  { id: "shield", x: 340, y: 790, label: "Server check", icon: ShieldCheckIcon, page: "security_overview", tone: "teal" },
  { id: "refused", x: 575, y: 790, label: "Refused", icon: XCircleIcon, page: "security_overview", tone: "red" },
  { id: "overview", x: 1005, y: 790, label: "Overview", icon: ShieldCheckIcon, page: "security_overview", tone: "teal" },
];

const LANES = [
  { title: "Payments", y: 20, height: 260 },
  { title: "Audit", y: 300, height: 360 },
  { title: "Security", y: 680, height: 190 },
];

// Solid: the next step. Dashed: written to or read from the audit trail.
const FLOWS = [
  "M180 112 C215 112 200 150 232 150",
  "M180 222 C215 222 200 150 232 150",
  "M345 118 C375 90 375 75 408 75",
  "M368 150 H408",
  "M345 182 C375 210 375 225 408 225",
  "M790 75 C850 75 860 135 926 143",
  "M790 150 H926",
  "M790 225 C850 225 860 165 926 157",
  "M180 465 C225 455 215 375 261 370",
  "M180 480 H261",
  "M415 480 H471",
  "M625 480 H681",
  "M180 790 H261",
  "M415 790 H496",
  "M650 790 H926",
];
const RECORDS = [
  "M1005 198 V428",
  "M415 370 H880 C940 370 960 395 970 428",
  "M835 480 H926",
  "M415 590 H880 C940 590 960 565 970 532",
  "M1005 528 V738",
];

const SIGNING_ROUTES = [
  { y: 75, amount: "< $5K", signers: ["Anyone*"] },
  { y: 150, amount: "$5K – $100K", signers: ["CFO", "CCO / Auditor"] },
  { y: 225, amount: "> $100K / VIP", signers: ["CFO", "CCO / Auditor", "CEO"] },
];

/** SVG group that behaves like a button. */
function Clickable({ label, onActivate, className, children }) {
  return (
    <g
      role="button"
      tabIndex={0}
      aria-label={label}
      className={`map-node ${className}`}
      onClick={onActivate}
      onKeyDown={(e) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault();
        onActivate();
      }}
    >
      {children}
    </g>
  );
}

function MapNode({ node, onNavigate }) {
  const { x, y, label, icon: Icon, step, tone, page } = node;
  const left = x - NODE.width / 2;
  const top = y - NODE.height / 2;
  return (
    <Clickable label={`Open ${label}`} className={`tone-${tone}`} onActivate={() => onNavigate(page)}>
      <rect className="map-box" x={left} y={top} width={NODE.width} height={NODE.height} rx="14" />
      <circle className="map-disc" cx={x} cy={y - 14} r="23" />
      <Icon className="" size={26} x={x - 13} y={y - 27} />
      <text className="map-label" x={x} y={y + 32}>{label}</text>
      {step && (
        <>
          <circle className="map-step" cx={left + 6} cy={top + 6} r="13" />
          <text className="map-step-text" x={left + 6} y={top + 11}>{step}</text>
        </>
      )}
    </Clickable>
  );
}

function Signer({ x, y, role }) {
  return (
    <g className="map-signer">
      <circle cx={x} cy={y - 18} r="8" />
      <path d={`M${x - 14} ${y + 7} a14 14 0 0 1 28 0 z`} />
      <text x={x} y={y + 23}>{role}</text>
    </g>
  );
}

function SigningRoute({ route, onNavigate }) {
  const { y, amount, signers } = route;
  return (
    <Clickable
      label={`${amount}: ${signers.join(" and ")} must sign. Open Approval matrix`}
      className="tone-amber"
      onActivate={() => onNavigate("payments_matrix")}
    >
      <rect className="map-box" x="410" y={y - 34} width="378" height="68" rx="14" />
      <text className="map-amount" x="424" y={y + 5}>{amount}</text>
      {signers.map((role, i) => (
        <Signer key={role} x={572 + i * 78} y={y} role={role} />
      ))}
      <KeyIcon className="" size={18} x={762} y={y - 28} />
    </Clickable>
  );
}

export function WorkflowPage({ onNavigate }) {
  return (
    <>
      <PageHeader title="Workflow map" description="Follow the arrows. Click any step to open it." />

      <div className="map-scroll">
        <svg className="workflow-map" viewBox="0 0 1120 890" role="group" aria-label="Workflow map">
          <defs>
            <marker id="map-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0 L10 5 L0 10 z" />
            </marker>
          </defs>

          {LANES.map(({ title, y, height }) => (
            <g key={title}>
              <rect className="map-lane" x="8" y={y} width="1104" height={height} rx="18" />
              <text className="map-lane-title" x="28" y={y + 30}>{title}</text>
            </g>
          ))}

          {FLOWS.map((d) => <path key={d} className="map-flow" d={d} markerEnd="url(#map-arrow)" />)}
          {RECORDS.map((d) => <path key={d} className="map-flow record" d={d} markerEnd="url(#map-arrow)" />)}

          <g className="map-decision">
            <path d="M300 86 L366 150 L300 214 L234 150 z" />
            <text x="300" y="158">$ ?</text>
          </g>

          {SIGNING_ROUTES.map((route) => (
            <SigningRoute key={route.amount} route={route} onNavigate={onNavigate} />
          ))}
          {NODES.map((node) => <MapNode key={node.id} node={node} onNavigate={onNavigate} />)}
        </svg>
      </div>

      <div className="map-legend">
        <span><i className="legend-line" /> Next step</span>
        <span><i className="legend-line dashed" /> Recorded in / read from the audit trail</span>
        <span>* Any committee member, never the requester</span>
      </div>
    </>
  );
}
