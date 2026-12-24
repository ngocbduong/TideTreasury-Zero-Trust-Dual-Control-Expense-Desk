// Expense desk state. The backend owns every rule and record; this hook only loads, submits and refreshes.

import { useCallback, useEffect, useRef, useState } from "react";
import actors from "../models/actors.json";
import demoExpenses from "../models/demoExpenses.json";
import { treasuryApi } from "../services/treasuryApi.js";
import { runExploitScenario } from "./exploitScenarios.js";

const ALL_ACTORS = [...actors.committee, ...actors.operators, actors.rogueActor];
const OPEN_STATUSES = new Set(["PENDING_REVIEW", "FLAGGED_FOR_COMPLIANCE", "APPROVED_QUORUM"]);

function toRequest({ payee, iban, amount, category, priority, invoiceRef, purpose }) {
  return {
    payee,
    iban_or_account: iban,
    amount,
    currency: "USD",
    category,
    priority,
    invoice_ref: invoiceRef,
    purpose,
  };
}

function summarize(expenses) {
  const totalUsd = (items) => items.reduce((sum, e) => sum + (e.approval.amount_usd ?? 0), 0);
  const disbursed = expenses.filter((e) => e.status === "DISBURSED");
  const pending = expenses.filter((e) => OPEN_STATUSES.has(e.status));
  return {
    totalDisbursed: totalUsd(disbursed),
    disbursedCount: disbursed.length,
    pendingVolume: totalUsd(pending),
    pendingCount: pending.length,
    totalClaimsCount: expenses.length,
  };
}

export function useExpenseDesk() {
  const [currentActorId, setCurrentActorId] = useState(actors.committee[0].id);
  const [activePage, setActivePage] = useState("workflow");
  const [expenses, setExpenses] = useState([]);
  const [ledger, setLedger] = useState(null);
  const [integrity, setIntegrity] = useState(null);
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [notification, setNotification] = useState(null);
  const [exploitResults, setExploitResults] = useState({});

  const currentActor = ALL_ACTORS.find((a) => a.id === currentActorId);
  const isCommittee = actors.committee.some((c) => c.id === currentActorId);

  const requestSeq = useRef(0);
  const refresh = useCallback(async () => {
    const seq = ++requestSeq.current;
    setLoading(true);
    try {
      const [nextHealth, nextExpenses, nextLedger, nextIntegrity] = await Promise.all([
        treasuryApi.health(),
        treasuryApi.listExpenses(currentActorId),
        isCommittee ? treasuryApi.listLedger(currentActorId) : null,
        isCommittee ? treasuryApi.verifyLedger(currentActorId) : null,
      ]);
      if (seq !== requestSeq.current) return; // a newer refresh (e.g. another identity) took over
      setHealth(nextHealth);
      setExpenses(nextExpenses);
      setLedger(nextLedger);
      setIntegrity(nextIntegrity);
      setLoadError(null);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setHealth(null);
      setLoadError(err.message);
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [currentActorId, isCommittee]);

  // Other pages also write to the ledger, so reload when switching back
  useEffect(() => {
    refresh();
  }, [refresh, activePage]);

  const notifyTimer = useRef(null);
  function notify(type, message) {
    clearTimeout(notifyTimer.current);
    setNotification({ type, message });
    notifyTimer.current = setTimeout(() => setNotification(null), 6000);
  }

  async function perform(action) {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      notify("error", err.message);
    } finally {
      await refresh();
      setBusy(false);
    }
  }

  // Retrying the same form reuses its key, so a lost response cannot create a second payment
  const lastSubmission = useRef({ body: null, key: null });

  const createExpense = (form) =>
    perform(async () => {
      const request = toRequest(form);
      const body = JSON.stringify([currentActorId, request]);
      if (lastSubmission.current.body !== body) {
        lastSubmission.current = { body, key: crypto.randomUUID() };
      }
      const created = await treasuryApi.submitExpense(request, lastSubmission.current.key, currentActorId);
      lastSubmission.current = { body: null, key: null };
      notify("success", `${created.id} submitted. ${created.approval.required_quorum} signature(s) required.`);
      setActivePage("payments_desk");
    });

  const signExpense = (expense) =>
    perform(async () => {
      const updated = await treasuryApi.signExpense(expense.id, currentActorId);
      notify(
        "success",
        updated.status === "DISBURSED"
          ? `${updated.id} has all its signatures and was disbursed.`
          : `Signature recorded (${updated.signatures.length} of ${updated.approval.required_quorum}).`
      );
    });

  const loadDemoExpenses = () =>
    perform(async () => {
      for (const { actorId, ...demo } of demoExpenses) {
        await treasuryApi.submitExpense(toRequest(demo), `demo-${demo.invoiceRef}`, actorId);
      }
      notify("success", `${demoExpenses.length} sample requests submitted.`);
    });

  const runExploit = (key) =>
    perform(async () => {
      const result = await runExploitScenario(key);
      setExploitResults((prev) => ({ ...prev, [key]: result }));
    });

  const exportEvidence = (fmt) => treasuryApi.downloadEvidence(fmt, currentActorId).catch((err) => notify("error", err.message));

  const previewQuorum = useCallback(
    (amount, priority) => treasuryApi.previewQuorum(amount, priority, currentActorId).catch(() => null),
    [currentActorId]
  );

  return {
    ...actors,
    currentActor,
    currentActorId,
    setCurrentActorId,
    expenses,
    ledger,
    integrity,
    health,
    isCommittee,
    loading,
    busy,
    loadError,
    activePage,
    setActivePage,
    notification,
    exploitResults,
    metrics: summarize(expenses),
    actions: { refresh, createExpense, signExpense, loadDemoExpenses, runExploit, exportEvidence, previewQuorum },
  };
}
