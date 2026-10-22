# Collected Skills & Design Standards for Dual-Control Expense Desk

This document consolidates skills collected from `agentic-awesome-skills` and `ux-ui-agent-skills` applied in this project.

---

## 1. Skills from `agentic-awesome-skills`

### A. `expense-management`
- **Domain Focus:** Structured expense claim lifecycle (Claim ID, payee, amount, currency, cost center, approver levels, category, receipt hashes, and status).
- **Threshold Rule:** Clear segregation between micro-expenses (automated / single-approver) and high-value capital/operating disbursements requiring executive committee quorum.
- **Data Model:** Standardized schema ensuring strict validation of amount, disbursement destination, and ledger linkage.

### B. `admin-access-register` & `windows/linux-privilege-escalation`
- **Security Focus:** Admin account register, privileged role demarcation, prevention of privilege escalation.
- **Separation of Duties (SoD):** System administration rights (infrastructure management) are strictly separated from financial authorization rights (disbursement quorum).
- **Self-Escalation Barrier:** No administrator can grant themselves authorization rights or alter approval policies unilaterally.

### C. `audit-logging` & `zero-trust`
- **Audit Ledger:** Append-only, tamper-evident log capturing every action (actor, timestamp, event type, cryptographic signature, result).
- **Zero-Trust Model:** Never trust database state alone; every state change and banking disbursement trigger must cryptographically prove that the required multi-signature threshold was met.

---

## 2. Design & UX Skills from `ux-ui-agent-skills`

### A. Anti-Slop Doctrine (`taste/design-taste.md`)
- **Fintech Trust Palette:** Deep obsidian surfaces (`#090d16`, `#0e1526`, `#151f36`), hairline borders (`#1e293b`), emerald accent for valid cryptosignatures (`#10b981`), amber for pending quorum (`#f59e0b`), and ruby red for blocked exploits (`#ef4444`).
- **Typography & Rhythm:** Clean monospace metrics for hashes and monetary amounts, high contrast (`wcag-aaa` compliance), deliberate density with asymmetry.
- **Zero Emoji Clutter:** Pure inline SVG icons (Lucide-grade design) with `currentColor`, eliminating amateur toy-like emoji visuals.
- **Crisp Microcopy:** Clear financial and security terminology ("Threshold Quorum", "Emergent Authority", "Cryptographic Co-Signature", "Tamper-Evident Ledger", "Blocked Exploit").

### B. High-Assurance Data Display (`components/data-display.md`)
- **Threshold Progress Indicators:** Visual representation of `k-of-n` signatures (e.g. 2 of 3 keys required).
- **Interactive Red-Team Attack Sandbox:** Step-by-step simulator allowing evaluators to attempt real-world attack vectors and observe TideCloak cryptographic barriers in real time.
- **Actor Impersonation Switcher:** Seamless switching between Submitter, Approvers (CFO, Compliance Officer, Auditor), and Rogue Admin to demonstrate multi-party workflows effortlessly.
