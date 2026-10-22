// Model for Expense entity and governance rules

export const ExpenseStatus = {
  PENDING_QUORUM: "PENDING_QUORUM",
  DISBURSED: "DISBURSED",
  REJECTED: "REJECTED",
};

export const ExpensePriority = {
  STANDARD: "STANDARD",
  FAST_TRACK_EMERGENCY: "FAST_TRACK_EMERGENCY",
  EMERGENCY_VIP: "EMERGENCY_VIP",
};

export class ExpenseModel {
  static create({ payee, amount, category, priority = "STANDARD", invoiceRef, requester, purpose, digestHash }) {
    const id = `EXP-2026-${Date.now().toString().slice(-4)}`;
    return {
      id,
      payee: payee.trim(),
      amount: parseFloat(amount),
      currency: "USD",
      category,
      priority,
      invoiceRef: invoiceRef.trim() || `INV-REF-${Date.now().toString().slice(-6)}`,
      requesterId: requester.id,
      requesterName: requester.name,
      purpose: purpose.trim() || "Operational capital disbursement.",
      submittedAt: new Date().toISOString(),
      status: ExpenseStatus.PENDING_QUORUM,
      signatures: [],
      digestHash: digestHash || "",
      disbursementToken: null,
    };
  }

  static requiresQuorum(amount, policy) {
    return amount >= (policy.highValueThresholdUSD || 5000);
  }

  static getRequiredQuorum(expense, policy = {}) {
    if (
      expense.priority === ExpensePriority.EMERGENCY_VIP ||
      expense.amount >= (policy.vipThresholdUSD || 1000000)
    ) {
      return policy.vipQuorumSignatures || 3;
    }
    if (expense.amount >= (policy.highValueThresholdUSD || 5000)) {
      return policy.standardQuorumSignatures || policy.minQuorumSignatures || 2;
    }
    return 1;
  }

  static getDoATier(expense, policy = {}) {
    const isVip =
      expense.priority === ExpensePriority.EMERGENCY_VIP ||
      expense.amount >= (policy.vipThresholdUSD || 1000000);

    if (isVip) {
      return {
        tier: 4,
        code: "DOA-T4",
        name: "Tier 4: Strategic & VIP Super-Quorum",
        shortBadge: "DoA Tier 4: VIP (> $1M)",
        badgeClass: "badge-doa-t4",
        thresholdLabel: "> $1,000,000 USD or VIP Emergency",
        requiredSignatures: 3,
        stages: [
          {
            stage: 1,
            label: "Financial Audit",
            targetRole: "Chief Financial Officer (CFO)",
            description: "Review of wire authenticity and cash reserves.",
          },
          {
            stage: 2,
            label: "Compliance & Risk Sign-off",
            targetRole: "CCO / Lead Internal Auditor",
            description: "Verification of AML/CFT, Sanctions, and Escrow mandate.",
          },
          {
            stage: 3,
            label: "Executive Ratification",
            targetRole: "Chief Executive Officer (CEO)",
            description: "Final executive threshold signature to authorize release.",
          },
        ],
      };
    }

    if (expense.amount >= 100000) {
      return {
        tier: 3,
        code: "DOA-T3",
        name: "Tier 3: Significant Capex & Infrastructure",
        shortBadge: "DoA Tier 3 ($100k - $1M)",
        badgeClass: "badge-doa-t3",
        thresholdLabel: "$100,000 – $1,000,000 USD",
        requiredSignatures: 2,
        stages: [
          {
            stage: 1,
            label: "Treasury Review",
            targetRole: "Chief Financial Officer (CFO)",
            description: "Budget allocation and capex verification.",
          },
          {
            stage: 2,
            label: "Governance Co-Signature",
            targetRole: "Compliance / Internal Audit",
            description: "Vendor procurement validation and contract sign-off.",
          },
        ],
      };
    }

    if (expense.amount >= (policy.highValueThresholdUSD || 5000)) {
      return {
        tier: 2,
        code: "DOA-T2",
        name: "Tier 2: Standard Operations & Cloud",
        shortBadge: "DoA Tier 2 ($5k - $100k)",
        badgeClass: "badge-doa-t2",
        thresholdLabel: "$5,000 – $100,000 USD",
        requiredSignatures: 2,
        stages: [
          {
            stage: 1,
            label: "Department Approval",
            targetRole: "Finance Approver (CFO / CCO)",
            description: "Operational validation and invoice matching.",
          },
          {
            stage: 2,
            label: "Dual-Control Second Key",
            targetRole: "Committee Co-Signer",
            description: "Independent second-pair of eyes co-signature.",
          },
        ],
      };
    }

    return {
      tier: 1,
      code: "DOA-T1",
      name: "Tier 1: Minor Operational Expense",
      shortBadge: "DoA Tier 1 (< $5k)",
      badgeClass: "badge-doa-t1",
      thresholdLabel: "< $5,000 USD",
      requiredSignatures: 1,
      stages: [
        {
          stage: 1,
          label: "Department Lead Review",
          targetRole: "Operations Lead / Approver",
          description: "Routine operational sign-off.",
        },
      ],
    };
  }

  static canUserSign(expense, actor, committee) {
    if (expense.status === ExpenseStatus.DISBURSED) {
      return { allowed: false, reason: "Expense has already been fully disbursed." };
    }

    const isCommitteeMember = committee.some((c) => c.id === actor.id);
    if (!isCommitteeMember) {
      return { allowed: false, reason: `Unauthorized: ${actor.name} is not on the approval committee.` };
    }

    // Four-Eyes Principle / Self-Approval Prevention
    if (expense.requesterId === actor.id) {
      return {
        allowed: false,
        reason: "Four-Eyes Principle violation: Requesters cannot approve their own disbursement.",
        isSelfApproval: true,
      };
    }

    const alreadySigned = expense.signatures.some((s) => s.approverId === actor.id);
    if (alreadySigned) {
      return { allowed: false, reason: "You have already attached your cryptographic signature to this claim." };
    }

    return { allowed: true };
  }

  static isQuorumReached(expense, policy) {
    const required = ExpenseModel.getRequiredQuorum(expense, policy);
    return expense.signatures.length >= required;
  }
}
