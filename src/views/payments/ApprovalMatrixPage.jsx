import React, { useEffect, useState } from "react";
import { CheckCircleIcon, KeyIcon } from "../../icons.jsx";
import { isOpen } from "../../controllers/useExpenseDesk.js";
import { treasuryApi } from "../../services/treasuryApi.js";
import { PageHeader } from "../PageHeader.jsx";
import { ApprovalRoute } from "./ApprovalRoute.jsx";
import { PaymentDetails } from "./PaymentDetails.jsx";
import { formatMoney, openSeats, pendingLabel, seatLabel, tierFor } from "./approvalLabels.js";

const COMMITTEE_SIZE = 4;
const usd = (amount) => formatMoney(amount, "USD");

function rangeLabel(tier, next) {
  if (tier.above_usd !== null) return `Over ${usd(tier.above_usd)}${tier.includes_vip ? " or VIP" : ""}`;
  if (tier.from_usd !== null) return `${usd(tier.from_usd)} – ${usd(next.above_usd)}`;
  return `Under ${usd(next.from_usd)}`;
}

export function ApprovalMatrixPage({
  people,
  committee,
  currentActor,
  expenses,
  selectedId,
  loading,
  disabled,
  onSelect,
  onSwitchActor,
  onSign,
  onReject,
  onPreviewQuorum,
}) {
  const currentActorId = currentActor.id;
  const [tiers, setTiers] = useState(null);
  const [error, setError] = useState(null);
  const [amount, setAmount] = useState("50000");
  const [vip, setVip] = useState(false);
  const [quorum, setQuorum] = useState(null);

  useEffect(() => {
    treasuryApi.approvalMatrix(currentActorId).then(setTiers, (err) => setError(err.message));
  }, [currentActorId]);

  // The server picks the branch, so the drawing cannot disagree with the rule
  useEffect(() => {
    let current = true;
    const value = Number(amount);
    if (!(value > 0)) {
      setQuorum(null);
      return undefined;
    }
    const timer = setTimeout(async () => {
      const result = await onPreviewQuorum(value, vip ? "EMERGENCY_VIP" : "STANDARD");
      if (current) setQuorum(result?.required_quorum ?? null);
    }, 200);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [amount, vip, onPreviewQuorum]);

  const open = expenses.filter(isOpen);
  const requests = [...open, ...expenses.filter((e) => !isOpen(e))];
  // While a new request is still loading, do not show another one in its place
  const selected = expenses.find((e) => e.id === selectedId) ?? (loading ? undefined : requests[0]);
  const rows = tiers?.map((tier, i) => ({
    ...tier,
    range: rangeLabel(tier, tiers[i + 1]),
    waiting: open.filter((e) => e.approval.required_quorum === tier.required_quorum).length,
  }));

  return (
    <>
      <PageHeader title="Approval matrix" description="Where each request is now, and who has to sign next." />
      {error && <div className="result-box blocked" role="alert">{error}</div>}

      {selected && (
        <ApprovalRoute
          expense={selected}
          committee={committee}
          currentActor={currentActor}
          disabled={disabled}
          onSwitchActor={onSwitchActor}
        />
      )}
      {selected && (
        <PaymentDetails
          key={`${selected.id}:${currentActorId}`}
          expense={selected}
          expenses={expenses}
          currentActor={currentActor}
          disabled={disabled}
          onSign={onSign}
          onReject={onReject}
        />
      )}

      <section className="card page-section">
        <h3>Requests you can see ({open.length} pending)</h3>
        {requests.length === 0 ? (
          <p className="section-note">{loading ? "Loading..." : "No requests to show for this identity. Submit one with AI invoice draft or New request."}</p>
        ) : (
          <RequestMatrix expenses={requests} committee={committee} selectedId={selected?.id} onSelect={onSelect} />
        )}
        <p className="section-note">Signatures may be given in any order. The route suggests the first one that is missing.</p>
      </section>

      {rows && (
        <details className="page-section approval-rules">
          <summary>Approval rules: who signs at which amount</summary>
          <section className="card page-section">
            <h3>Approval tree</h3>
            <div className="tree-controls">
              <div className="form-group">
                <label className="form-label" htmlFor="tree-amount">Try an amount (USD)</label>
                <input id="tree-amount" className="form-input mono" type="number" min="0.01" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} />
              </div>
              <label className="review-check">
                <input type="checkbox" checked={vip} onChange={(e) => setVip(e.target.checked)} />
                Emergency VIP request
              </label>
            </div>
            <ApprovalTree rows={rows} activeQuorum={quorum} />
            <p className="section-note">
              A high-risk flag, such as a split payment, a duplicate invoice or a changed bank account, raises a small
              request to two signatures. Any committee member can reject a request, with a reason.
            </p>
          </section>

          <section className="card page-section">
            <h3>Who can sign what</h3>
            <PeopleMatrix rows={rows} people={people} currentActorId={currentActorId} activeQuorum={quorum} />
            <p className="section-note">Nobody can sign a request they submitted, including one the AI agent drafted for them.</p>
          </section>
        </details>
      )}
    </>
  );
}

const COLUMNS_X = [180, 520, 860];

function ApprovalTree({ rows, activeQuorum }) {
  const active = rows.find((r) => r.required_quorum === activeQuorum);
  const summary = active
    ? `This amount needs ${active.required_quorum === 1 ? "1 signature" : `${active.required_quorum} signatures`}: ${active.seats.map((s) => seatLabel(s.roles).who).join(" + ")}.`
    : "Enter an amount to see its branch.";
  // Drawn last, so that the highlighted branch lies over the shared lines
  const ordered = rows.map((row, i) => ({ row, x: COLUMNS_X[i] })).sort((a, b) => (a.row === active) - (b.row === active));

  return (
    <>
      <p aria-live="polite"><strong>{summary}</strong></p>
      <div className="map-scroll">
        <svg className="workflow-map approval-tree" viewBox="0 0 1040 520" role="img" aria-label={`Approval tree. ${summary}`}>
          <rect className="map-box" x="420" y="8" width="200" height="48" rx="12" />
          <text className="map-label" x="520" y="38">Payment request</text>
          <path className="map-flow" d="M520 56 V78" />
          <g className="map-decision">
            <path d="M520 78 L620 118 L520 158 L420 118 z" />
            <text className="map-label" x="520" y="123" style={{ fontSize: 15 }}>Amount?</text>
          </g>

          {ordered.map(({ row, x }) => (
            <TreeBranch key={row.required_quorum} row={row} x={x} active={row === active} />
          ))}

          <rect className="map-box" x="420" y="464" width="200" height="48" rx="12" />
          <text className="map-label" x="520" y="494">Paid</text>
        </svg>
      </div>
    </>
  );
}

function TreeBranch({ row, x, active }) {
  const signerX = row.seats.map((_, i) => x + (i - (row.seats.length - 1) / 2) * 106);
  return (
    <g className={`tree-branch ${active ? "active" : ""}`}>
      <path className="map-flow" d={x === 520 ? "M520 158 V200" : `M520 158 V180 H${x} V200`} />
      <rect className="map-box" x={x - 150} y="200" width="300" height="74" rx="12" />
      <text className="map-amount" x={x} y="230">{row.range}</text>
      <text className="tree-note" x={x} y="256">
        {tierFor(row.required_quorum).label} · {row.waiting} waiting
      </text>

      {row.seats.map((seat, i) => {
        const anyone = seat.roles.length === COMMITTEE_SIZE;
        return (
          <g key={seat.roles.join()} className="map-signer">
            <path className="map-flow" style={{ fill: "none" }} d={`M${x} 274 V294 H${signerX[i]} V318`} />
            <circle cx={signerX[i]} cy="334" r="10" />
            <path d={`M${signerX[i] - 18} 366 a18 18 0 0 1 36 0 z`} />
            <text x={signerX[i]} y="386" style={{ fontSize: 13 }}>{anyone ? "Any committee member" : seat.roles.join(" / ")}</text>
            <path className="map-flow" style={{ fill: "none" }} d={`M${signerX[i]} 396 V420 H${x}`} />
          </g>
        );
      })}
      <path className="map-flow" d={x === 520 ? "M520 420 V464" : `M${x} 420 V442 H520 V464`} />
    </g>
  );
}

function authority(person, tier) {
  const seat = tier.seats.find((s) => s.roles.includes(person.role));
  if (!seat) return null;
  if (seat.roles.length === COMMITTEE_SIZE) return "Any one";
  return seat.roles.length > 1 ? "One of two" : "Must sign";
}

function PeopleMatrix({ rows, people, currentActorId, activeQuorum }) {
  return (
    <div className="table-scroll">
      <table className="doa-table matrix">
        <thead>
          <tr>
            <th>Amount</th>
            {people.map((p) => (
              <th key={p.id} className={p.id === currentActorId ? "is-you" : undefined}>
                {p.role}
                <small>{p.name}</small>
              </th>
            ))}
            <th>AI agent<small>Drafts only</small></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.required_quorum} className={row.required_quorum === activeQuorum ? "active" : undefined}>
              <td>
                <span className="mono">{row.range}</span>
              </td>
              {[...people, { id: "agent", role: "AGENT" }].map((p) => {
                const label = authority(p, row);
                return (
                  <td key={p.id}>
                    {label ? (
                      <span className={`matrix-cell ${label === "Must sign" ? "tone-good" : "tone-warn"}`}>
                        <KeyIcon className="w-4 h-4" /> {label}
                      </span>
                    ) : (
                      <span className="text-muted">No</span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const SEAT_COLUMNS = ["CFO", "CCO", "CEO"]; // the first role of each mandatory seat

function SeatState({ expense, seat, committee }) {
  if (!seat) return <span className="text-muted">Not needed</span>;
  if (seat.signed_by) {
    return <span className="matrix-cell tone-good"><CheckCircleIcon className="w-4 h-4" /> {seat.signed_by}</span>;
  }
  if (!isOpen(expense)) return <span className="text-muted">Not signed</span>;
  const { people } = openSeats(expense, committee).find((s) => s.seat === seat);
  const who = people.length > 2 ? seatLabel(seat.roles).who : people.map((p) => p.name).join(" or ");
  return <span className="tone-warn">{who || "Nobody available"}</span>;
}

function RequestMatrix({ expenses, committee, selectedId, onSelect }) {
  return (
    <div className="table-scroll">
      <table className="doa-table matrix">
        <thead>
          <tr>
            <th>Request</th>
            <th>Amount</th>
            <th>Pending with</th>
            <th>Finance</th>
            <th>Compliance</th>
            <th>Executive</th>
          </tr>
        </thead>
        <tbody>
          {expenses.map((e) => {
            const { seats } = e.approval;
            const state = (seat) => <SeatState expense={e} seat={seat} committee={committee} />;
            return (
              <tr key={e.id} className={e.id === selectedId ? "active" : undefined}>
                <td>
                  <button className="link-button" aria-pressed={e.id === selectedId} onClick={() => onSelect(e.id)}>{e.payee}</button>
                  <br />
                  <span className="expense-id-tag">{e.id}</span>
                </td>
                <td className="mono">{formatMoney(e.amount, e.currency)}</td>
                <td><strong>{pendingLabel(e, committee)}</strong></td>
                {seats.length === 1 ? (
                  <td colSpan={SEAT_COLUMNS.length}>{state(seats[0])}</td>
                ) : (
                  SEAT_COLUMNS.map((role) => <td key={role}>{state(seats.find((s) => s.roles[0] === role))}</td>)
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
