// Expense Controller managing business operations & TideCloak policy enforcement

import { ExpenseModel, ExpenseStatus } from "../models/ExpenseModel.js";
import { AuditModel } from "../models/AuditModel.js";
import {
  computeExpenseDigest,
  signExpensePayload,
  generateEmergentReleaseToken,
  computeChainHash,
} from "./cryptoService.js";

export class ExpenseController {
  static async submitExpense({
    payee,
    amount,
    category,
    priority = "STANDARD",
    invoiceRef,
    purpose,
    currentActor,
    auditLogs,
    dispatch,
  }) {
    const rawExpense = {
      payee,
      amount,
      currency: "USD",
      category,
      priority,
      invoiceRef,
      requesterId: currentActor.id,
    };

    const digest = await computeExpenseDigest(rawExpense);
    const newExpense = ExpenseModel.create({
      payee,
      amount,
      category,
      priority,
      invoiceRef,
      requester: currentActor,
      purpose,
      digestHash: digest,
    });

    const requiredQuorum = ExpenseModel.getRequiredQuorum(newExpense, {
      vipThresholdUSD: 1000000,
      highValueThresholdUSD: 5000,
      vipQuorumSignatures: 3,
      standardQuorumSignatures: 2,
    });

    const prevHash = auditLogs[0]?.hash || "GENESIS_BLOCK";
    const auditHash = await computeChainHash(prevHash, {
      actor: currentActor.name,
      action: "PROPOSE_DISBURSEMENT",
      timestamp: new Date().toISOString(),
      details: `${newExpense.id}: ${newExpense.payee} ($${newExpense.amount})`,
    });

    const auditEntry = AuditModel.createEntry({
      actor: currentActor.name,
      action: "PROPOSE_DISBURSEMENT",
      details: `Submitted ${newExpense.id} for $${newExpense.amount.toLocaleString()} to ${newExpense.payee}. Quorum required: ${requiredQuorum} of 4 keys (${newExpense.priority === "EMERGENCY_VIP" ? "VIP Super-Quorum" : "Standard Dual-Control"}).`,
      hash: auditHash,
      verified: true,
    });

    dispatch({
      type: "ADD_EXPENSE",
      payload: newExpense,
      audit: auditEntry,
    });

    return { success: true, expenseId: newExpense.id };
  }

  static async signExpense({ expense, currentActor, committee, policy, auditLogs, dispatch }) {
    // 1. Verify eligibility via Model
    const validation = ExpenseModel.canUserSign(expense, currentActor, committee, policy);
    if (!validation.allowed) {
      if (validation.isSelfApproval) {
        // Log blocked attempt to audit ledger
        const prevHash = auditLogs[0]?.hash || "GENESIS_BLOCK";
        const blockHash = await computeChainHash(prevHash, {
          actor: currentActor.name,
          action: "BLOCKED_SELF_APPROVAL",
          timestamp: new Date().toISOString(),
          details: `Four-Eyes Violation on ${expense.id}`,
        });

        const blockedAudit = AuditModel.createEntry({
          actor: currentActor.name,
          action: "BLOCKED_SELF_APPROVAL_ATTEMPT",
          details: `Four-Eyes Violation: Requester ${currentActor.name} attempted to self-approve ${expense.id}. Request was blocked by TideCloak policy.`,
          hash: blockHash,
          verified: false,
        });

        dispatch({ type: "LOG_AUDIT", audit: blockedAudit });
      } else if (validation.isStageGated) {
        // Log stage-gate bypass attempt to audit ledger
        const prevHash = auditLogs[0]?.hash || "GENESIS_BLOCK";
        const blockHash = await computeChainHash(prevHash, {
          actor: currentActor.name,
          action: "BLOCKED_STAGE_GATE_BYPASS",
          timestamp: new Date().toISOString(),
          details: `Out-of-order signature attempt on ${expense.id}`,
        });

        const blockedAudit = AuditModel.createEntry({
          actor: `${currentActor.name} (${currentActor.title})`,
          action: "BLOCKED_STAGE_GATE_BYPASS",
          details: `Delegation of Authority Violation: ${currentActor.name} attempted to bypass Stage ${validation.activeStage?.stage} (${validation.activeStage?.label}). Blocked: sequential workflow requires ${validation.activeStage?.targetRole} first.`,
          hash: blockHash,
          verified: false,
        });

        dispatch({ type: "LOG_AUDIT", audit: blockedAudit });
      }

      return { success: false, error: validation.reason };
    }

    // 2. Generate signature
    const signature = await signExpensePayload(expense.digestHash, currentActor);
    const nextSignatures = [...expense.signatures, signature];
    const requiredQuorum = ExpenseModel.getRequiredQuorum(expense, policy);
    const isQuorum = nextSignatures.length >= requiredQuorum;

    let disbursementToken = null;
    if (isQuorum) {
      disbursementToken = await generateEmergentReleaseToken(expense.digestHash, nextSignatures);
    }

    // 3. Log audit entry
    const prevHash = auditLogs[0]?.hash || "GENESIS_BLOCK";
    const auditHash = await computeChainHash(prevHash, {
      actor: `${currentActor.name} (${currentActor.title})`,
      action: isQuorum ? "QUORUM_REACHED_DISBURSED" : "RECORD_THRESHOLD_SIGNATURE",
      timestamp: new Date().toISOString(),
      details: isQuorum
        ? `Quorum reached (${nextSignatures.length}/${requiredQuorum}) for ${expense.id}. Emergent Authority token generated.`
        : `Attached signature ${nextSignatures.length}/${requiredQuorum} for ${expense.id}.`,
    });

    const auditEntry = AuditModel.createEntry({
      actor: `${currentActor.name} (${currentActor.title})`,
      action: isQuorum ? "QUORUM_REACHED_DISBURSED" : "RECORD_THRESHOLD_SIGNATURE",
      details: isQuorum
        ? `Quorum reached (${nextSignatures.length}/${requiredQuorum}). TideCloak Emergent Authority token generated. Disbursed $${expense.amount.toLocaleString()} to ${expense.payee}.`
        : `Attached signature ${nextSignatures.length}/${requiredQuorum} for ${expense.id}. Key: ${currentActor.keyId}.`,
      hash: auditHash,
      verified: true,
    });

    dispatch({
      type: "ADD_SIGNATURE",
      expenseId: expense.id,
      signature,
      disbursementToken,
      isQuorum,
      audit: auditEntry,
    });

    return {
      success: true,
      isQuorum,
      count: nextSignatures.length,
      requiredQuorum,
      disbursementToken,
    };
  }
}
