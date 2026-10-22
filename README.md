# TideTreasury — Zero-Trust Dual-Control Expense Desk

[![built with TideCloak](https://img.shields.io/badge/built%20with-TideCloak-004B49)](https://tide.org/tidecloak)

## Project overview

TideTreasury is a zero-trust financial disbursement platform enforcing cryptographic multi-signature quorum on high-value expenses to mathematically eliminate single-admin privilege abuse, emergency bypass fraud, and AI Deepfake CEO scams. Built with TideCloak.

### 1. Vision & originality
Corporate finance relies on policy checklists, but technical superadmins, rogue insiders, and AI Deepfake impostors exploit emergency fast-tracks to bypass dual-control. TideTreasury replaces human trust with threshold cryptography: no disbursement over $5,000 can execute without emergent co-signatures from independent committee keys.

### 2. Trust constraint insight
Enterprise ERPs suffer from the "Privilege Paradox" and "Urgency Vulnerability". In the 2026 Intesa Sanpaolo case, AI voice cloning mimicked the CEO to trick an executive into transferring €95M (~2,770B VND) under the guise of an "urgent secret M&A deal". Verbal orders and administrative overrides bypass standard checks.

### 3. Value & impact
Protects organizations and community treasuries from insider embezzlement and sophisticated AI social engineering. CFOs, compliance leads, and auditors gain mathematical assurance: even if an executive is tricked by deepfakes, funds cannot leave the bank without independent cryptographic co-signatures from physical hardware enclaves.

### 4. Why TideCloak matters
TideCloak's Emergent Authority decentralizes control. No master private key exists in any database or memory space. Authority only emerges when identity, policy, and quorum (2-of-4 for standard, 3-of-4 Super-Quorum for VIP/M&A) are cryptographically combined. Emergency override attempts, privilege escalation, and self-approval are intercepted and rejected at the enclave layer.

### 5. Prototype & storytelling
The live demo features a financial desk with fast-track emergency protocols and an interactive Red-Team Sandbox with 5 vectors—including the €95M Intesa Sanpaolo AI Deepfake CEO fraud simulation. Evaluators can trigger the attack and observe TideCloak's cryptographic barrier in action.

---

## Setup & Instructions

### 1. Run TideCloak via Docker
```bash
docker run -d -p 8080:8080 \
  -e KC_BOOTSTRAP_ADMIN_USERNAME=admin \
  -e KC_BOOTSTRAP_ADMIN_PASSWORD=password \
  tideorg/tidecloak-dev:latest
```
*TideCloak admin console is accessible at `http://localhost:8080` (admin / password).*

### 2. Install Dependencies & Run App
```bash
cd newProject
npm install
npm run dev
```
Open **`http://localhost:5174`** in your browser.

---

## Demo Guide & Interactive Roles

The top navbar provides a one-click **Identity Switcher** to easily demonstrate multi-party governance:

1. **Evelyn Vance-Cross (CEO)**: Key Holder 1 (`TIDE-KEY-ED25519-CEO-0001`).
2. **Marcus Vance (CFO)**: Key Holder 2 (`TIDE-KEY-ED25519-CFO-9041`).
3. **Elena Rostova (CCO)**: Key Holder 3 (`TIDE-KEY-ED25519-CCO-4412`).
4. **David Kim (Auditor)**: Key Holder 4 (`TIDE-KEY-ED25519-AUD-7783`).
5. **Alice Chen / James Jackson**: Treasury & Operations leads submitting proposals.
6. **Vulnerable IT SuperAdmin**: Rogue insider with raw database access.

### Recommended 2-Minute Demo Flow for Judges:
1. **The Possibility & DoA Flow (0:00 - 0:30)**: Click **"View Delegation of Authority (DoA) Matrix"** to showcase corporate financial limits. View `EXP-2026-001` (DoA Tier 3: 2 stages) and `EXP-2026-005` ($12.5M Secret M&A - DoA Tier 4 VIP: 3 stages). Notice the **Sequential Stepper Timeline** tracking `Stage 1: Finance ➔ Stage 2: Compliance ➔ Stage 3: CEO Ratification`. Even if the **CEO** signs `EXP-2026-005`, the transaction stays in `PENDING_QUORUM (1/3)` until CFO + CCO/Auditor co-sign!
2. **The Constraint & Real-World Case (0:30 - 1:00)**: Highlight the real-world Intesa Sanpaolo case (€95M / 2.770 tỷ VNĐ lost to AI Deepfake CEO calls). Explain how traditional systems allow "Emergency VIP Overrides" that bypass dual-control when an executive is tricked.
3. **Red-Team Exploit Sandbox (1:00 - 1:40)**: Open the **Red-Team Exploit Sandbox** tab (5 Vectors). Run **Vector 5: AI Deepfake CEO Fraud** to observe TideCloak intercepting the emergency bypass request. Then demonstrate the other attacks (Privilege Escalation, Self-Approval, Policy Downgrade, Direct SQL Forgery).
4. **What Changes (1:40 - 2:00)**: Open the **Tamper-Evident Audit Ledger** showing cryptographically hash-chained proof of all approvals and blocked security attacks.
