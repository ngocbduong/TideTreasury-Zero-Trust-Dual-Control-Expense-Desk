// React Custom Controller Hook connecting Model & View

import { useReducer, useState } from "react";
import seedData from "../models/seed.json";
import { ExpenseController } from "./ExpenseController.js";
import { ExploitController } from "./ExploitController.js";

function deskReducer(state, action) {
  switch (action.type) {
    case "ADD_EXPENSE": {
      return {
        ...state,
        expenses: [action.payload, ...state.expenses],
        auditLogs: [action.audit, ...state.auditLogs],
      };
    }
    case "ADD_SIGNATURE": {
      const updatedExpenses = state.expenses.map((exp) => {
        if (exp.id !== action.expenseId) return exp;
        const newSignatures = [...exp.signatures, action.signature];
        return {
          ...exp,
          signatures: newSignatures,
          status: action.isQuorum ? "DISBURSED" : "PENDING_QUORUM",
          disbursementToken: action.disbursementToken || exp.disbursementToken,
        };
      });
      return {
        ...state,
        expenses: updatedExpenses,
        auditLogs: [action.audit, ...state.auditLogs],
      };
    }
    case "LOG_AUDIT": {
      return {
        ...state,
        auditLogs: [action.audit, ...state.auditLogs],
      };
    }
    default:
      return state;
  }
}

export function useExpenseDesk() {
  const [state, dispatch] = useReducer(deskReducer, {
    committee: seedData.committee,
    operators: seedData.operators,
    rogueActor: seedData.rogueActor,
    policy: seedData.policy,
    expenses: seedData.expenses,
    auditLogs: seedData.auditLogs,
  });

  const allActors = [
    ...state.committee,
    ...state.operators,
    state.rogueActor,
  ];

  const [currentActorId, setCurrentActorId] = useState(state.committee[0].id);
  const [activeTab, setActiveTab] = useState("desk");
  const [notification, setNotification] = useState(null);
  const [exploitResults, setExploitResults] = useState({});

  const currentActor = allActors.find((a) => a.id === currentActorId) || allActors[0];
  const isApprover = state.committee.some((c) => c.id === currentActor.id);

  function notify(type, message) {
    setNotification({ type, message });
    setTimeout(() => setNotification(null), 6000);
  }

  async function handleCreateExpense(formData) {
    const res = await ExpenseController.submitExpense({
      ...formData,
      currentActor,
      auditLogs: state.auditLogs,
      dispatch,
    });
    if (res.success) {
      notify("success", `Expense ${res.expenseId} submitted for Quorum authorization.`);
      setActiveTab("desk");
    }
  }

  async function handleSignExpense(expense) {
    const res = await ExpenseController.signExpense({
      expense,
      currentActor,
      committee: state.committee,
      policy: state.policy,
      auditLogs: state.auditLogs,
      dispatch,
    });

    if (res.success) {
      notify(
        "success",
        res.isQuorum
          ? `Quorum reached! Emergent Authority disbursed $${expense.amount.toLocaleString()}.`
          : `Cryptographic signature recorded (${res.count}/${res.requiredQuorum} required).`
      );
    } else {
      notify("error", res.error);
    }
  }

  async function handleRunExploit(exploitKey) {
    let result = null;
    if (exploitKey === "self_escalation") {
      result = await ExploitController.runPrivilegeEscalation({
        rogueActor: state.rogueActor,
        auditLogs: state.auditLogs,
        dispatch,
      });
    } else if (exploitKey === "self_approval") {
      result = await ExploitController.runSelfApproval({
        rogueActor: state.rogueActor,
        auditLogs: state.auditLogs,
        dispatch,
      });
    } else if (exploitKey === "policy_override") {
      result = await ExploitController.runPolicyOverride({
        rogueActor: state.rogueActor,
        auditLogs: state.auditLogs,
        dispatch,
      });
    } else if (exploitKey === "db_forgery") {
      result = await ExploitController.runDatabaseForgery({
        rogueActor: state.rogueActor,
        auditLogs: state.auditLogs,
        dispatch,
      });
    } else if (exploitKey === "ai_deepfake_ceo") {
      result = await ExploitController.runAiDeepfakeCeoFraud({
        auditLogs: state.auditLogs,
        dispatch,
      });
    }

    if (result) {
      setExploitResults((prev) => ({ ...prev, [exploitKey]: result }));
      notify("error", "Exploit attempt intercepted and blocked by TideCloak Emergent Authority.");
    }
  }

  // Summary Metrics Breakdown
  const disbursedExpenses = state.expenses.filter((e) => e.status === "DISBURSED");
  const pendingExpenses = state.expenses.filter((e) => e.status === "PENDING_QUORUM");

  const totalDisbursed = disbursedExpenses.reduce((sum, e) => sum + e.amount, 0);
  const disbursedCount = disbursedExpenses.length;

  const pendingVolume = pendingExpenses.reduce((sum, e) => sum + e.amount, 0);
  const pendingCount = pendingExpenses.length;

  const blockedCount = state.auditLogs.filter(
    (a) => a.action.startsWith("ATTACK_BLOCKED") || a.action.startsWith("BLOCKED_")
  ).length;

  return {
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
    metrics: {
      totalDisbursed,
      disbursedCount,
      pendingVolume,
      pendingCount,
      totalClaimsCount: state.expenses.length,
      blockedCount,
      requiredQuorum: `${state.policy.standardQuorumSignatures || 2} of 4 (Std) / ${state.policy.vipQuorumSignatures || 3} of 4 (VIP)`,
    },
    actions: {
      createExpense: handleCreateExpense,
      signExpense: handleSignExpense,
      runExploit: handleRunExploit,
      notify,
    },
  };
}
