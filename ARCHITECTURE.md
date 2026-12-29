# TideTreasury v2.0 — System Architecture & Audit Workflows

This document provides the **C4 Architecture Diagrams (Context, Container & Hexagonal Component)**, **Sequence Diagrams** (Preventive Controls & Detective Audit Pipeline), and the **End-to-End IFRS / ISA Audit Workflow** for **TideTreasury v2.0**.

All diagrams are rendered natively in GitHub Markdown using Mermaid and reflect the live codebase (the audit engine is `100% Local-First & Zero-LLM`; the optional invoice agent in 3C is not).

---

## 1. C4 Level 1 — System Context Diagram

```mermaid
flowchart TD
    CFO["CFO / Treasury Approvers<br/>(Standard & VIP Quorum Signers)"]
    AUD["External & Internal Auditors<br/>(IFRS / ISA / ITGC / SAP GRC)"]
    REQ["Finance Requester<br/>(Disbursement Submitter)"]

    SYS["TideTreasury v2.0 Platform<br/>Zero-Trust Dual-Control Expense Desk<br/>& Full-IFRS Local Audit Engine"]

    ERP["Enterprise ERP / SAP Exports<br/>(Trial Balance, BKPF/BSEG, USR02, .csv / .xlsx)"]
    DOCS["Supporting Audit Evidence<br/>(Invoices, Receipts: .png / .jpg / .pdf / .txt)"]
    KEY["Approver's browser<br/>(Holds the private ECDSA key)"]

    REQ -->|"Submits disbursement + Idempotency-Key"| SYS
    CFO -->|"Approves via 2-of-4 / 3-of-4 Quorum"| SYS
    AUD -->|"Runs Planning, 12-Cycle IFRS, JET, MUS & OCR Vouching"| SYS
    ERP -->|"Multipart Streaming Upload up to 50 MB"| SYS
    DOCS -->|"Single / Batch OCR Vouching"| SYS
    CFO --- KEY
    KEY -->|"Signature, checked with the public key"| SYS
```

---

## 2. C4 Level 2 & 3 — Container & Hexagonal Component Diagram

TideTreasury enforces strict **Hexagonal Architecture (Ports & Adapters)** and **SOLID** principles: the pure Python `domain/` core has **zero** imports from FastAPI, SQLite, OCR libraries, or TideCloak.

```mermaid
flowchart TD
    subgraph FE["Frontend Container — React + Vite (Headless UI)"]
        UI["Views: payments/, audit/, security/"]
        HOOK["Controllers: useExpenseDesk, useAuditScanner, exploitScenarios (State & API Orchestration)"]
        API["Services: treasuryApi.js (JSON + Multipart FormData)"]
        UI --> HOOK --> API
    end

    subgraph BE["Backend Container — FastAPI Composition Root (http_api.py)"]
        ROUTES["HTTP / Multipart REST Endpoints & Swagger UI"]

        subgraph APP["Application Layer (Orchestration & Atomic UoW)"]
            DSVC["DisbursementService + ApprovalPipeline"]
            PSVC["PlanningService (ISA 315/320/520)"]
            CSVC["CycleAuditService (ISA 330 Full-IFRS)"]
            SSVC["ErpScannerService (SAP SoD, JET, MUS, Whitelist)"]
            VSVC["VouchingService (ISA 500 Single & Batch OCR)"]
            ASVC["AuditService (Integrity Verify & Evidence Export)"]
        end

        subgraph DOM["Domain Layer (Pure Python — Zero Framework Imports)"]
            SM["ExpenseStateMachine & Policies (SoD, Stage-Gate, Quorum)"]
            AR["PreliminaryAnalyticalEngine (TB Integrity, OM/PM/CTT, Flux, Ratios)"]
            CA["CycleAssertionAuditEngine (12 Full-IFRS Cycles x 6 Assertions)"]
            JET["JournalAuditEngine (HBOS, FTD Benford 10-99, Co-Occurrence Graph, 0-100 Score)"]
            STAT["MonetaryUnitSampler (ISA 530), Stratification, IQR/Z-Score"]
            VOUCH["DocumentVouchingEngine (Spatial Layout Parser & Snip Highlights)"]
            LEDGER["SHA-256 Hash-Chained Ledger Verification"]
        end

        subgraph ADP["Infrastructure Adapters (Implementing typing.Protocol Ports)"]
            SQL["SQLiteUnitOfWork (Append-Only DB Triggers + expected_patterns)"]
            ING["FileIngestionAdapter (.csv & openpyxl .xlsx Streaming)"]
            OCR["LocalOcrAdapter (RapidOCR ONNX / Tesseract / pypdf)"]
            AUTH["LocalIdentityVerifier & Fail-Closed Circuit Breaker"]
            EXP["JsonEvidenceExporter & CsvEvidenceExporter"]
        end
    end

    API -->|"Bearer Token + HTTPS/JSON + FormData"| ROUTES
    ROUTES --> DSVC & PSVC & CSVC & SSVC & VSVC & ASVC
    DSVC --> SM & AUTH & SQL
    PSVC --> AR & SQL
    CSVC --> CA & SQL
    SSVC --> JET & STAT & SQL
    VSVC --> VOUCH & OCR & SQL
    ASVC --> LEDGER & EXP & SQL
    ROUTES --> ING
```

---

## 3. Sequence Diagrams

### 3A. Preventive Dual-Control Disbursement & Tamper-Evident Signing (SOX 404 / EU DORA)

```mermaid
sequenceDiagram
    actor Req as Finance Requester
    actor App as Committee Approvers (CFO / CCO)
    participant API as FastAPI Adapter
    participant Pipe as ApprovalPipeline (SoD + Stage-Gate)
    participant Fraud as FraudScreeningEngine
    participant Ver as Signature Verifier (Circuit Breaker)
    participant DB as SQLite Append-Only Ledger

    Req->>API: POST /api/expenses (Idempotency-Key + Payload)
    API->>Fraud: Screen Split-Tx, Dup Invoice, Off-Hours
    Fraud-->>API: RiskFlags + Escalated Quorum (2-of-4 or 3-of-4)
    API->>DB: Atomic UoW: Save Expense (PENDING) + Append SHA-256 Ledger
    DB-->>Req: 200 OK (Expense Created)

    App->>App: Recompute digest from the screen, sign with own key
    App->>API: POST /api/expenses/{id}/sign (signature)
    API->>Pipe: Verify SoD (No Self-Approval, No IT SuperAdmin) & VIP Stage-Gate
    alt Governance Violation
        Pipe-->>API: Raise GovernanceViolationError (403)
        API->>DB: Log BLOCKED Attempt to Immutable audit_ledger
        API-->>App: 403 Forbidden (Compliance Ref)
    else Policy Passed
        Pipe->>Ver: Check digest, earlier signatures and new signature
        Ver-->>Pipe: Valid (anything else is refused and logged)
        Pipe->>DB: Atomic UoW: Update Status (APPROVED -> DISBURSED) + Chain SHA-256
        DB-->>App: 200 OK (Signed / Disbursed)
    end
```

### 3B. End-to-End Detective Audit & Local Visual OCR Vouching (ISA 315 → ISA 500)

```mermaid
sequenceDiagram
    actor Aud as External / Internal Auditor
    participant UI as Audit pages (React)
    participant API as FastAPI Backend
    participant Plan as PlanningService (ISA 315/320/520)
    participant Cyc as CycleAuditService (Full-IFRS)
    participant Scan as ErpScannerService (JET + MUS)
    participant OCR as VouchingService (Local Zero-LLM OCR)
    participant DB as Append-Only Audit Ledger

    Aud->>UI: Step 0 — Upload Trial Balance CY vs PY (.csv / .xlsx)
    UI->>API: POST /api/upload/planning/analytical-review
    API->>Plan: Check Debit==Credit, Roll-Forward, OM/PM/CTT, Flux & Ratios
    Plan->>DB: Append PLANNING_ANALYTICAL_REVIEW (SHA-256)
    Plan-->>UI: Materiality (PM/CTT) + Recommended High-Risk Cycles

    Aud->>UI: Step 1 — Tick In-Scope IFRS Cycles & Upload Sub-Ledger
    UI->>API: POST /api/upload/audit/cycles/analyze (inherits PM & CTT)
    API->>Cyc: Run 30 Substantive Tests across Selected Cycles (BS/P&L/CF)
    Cyc->>DB: Append CYCLE_ASSERTION_AUDIT (SHA-256)
    Cyc-->>UI: 12x6 Full-IFRS Assertions Matrix + Per-Cycle Submenu

    Aud->>UI: Step 2 & 3 — Upload Large GL (25k+ rows .csv / .xlsx)
    UI->>API: POST /api/upload/scanner/journal-entries (inherits PM & CTT)
    API->>Scan: Run JET + HBOS + FTD Benford + Graph + 0-100 Score + MUS Sample
    Scan->>DB: Load expected_patterns Whitelist & Append Scan Proof
    Scan-->>UI: Risk Triage Queue (0-100) + MUS Sample Table

    Aud->>UI: Step 4 — Upload Invoice(s) for MUS Sample (Single or Batch)
    UI->>API: POST /api/vouching/verify or /api/vouching/batch
    API->>OCR: Local RapidOCR/pypdf -> Spatial Parser -> Bounding-Box Snips
    OCR->>DB: Append DOCUMENT_VOUCHING_OCR (File SHA-256)
    OCR-->>UI: Visual Snipping Overlay (Green MATCHED / Red MISMATCH)
```

### 3C. AI Invoice Intake (off by default)

The audit engine stays Zero-LLM. Only this intake step may use a model, and the model has no tool to submit or sign.

```mermaid
sequenceDiagram
    actor E as Employee
    participant A as AgentIntakeService
    participant L as Model (untrusted)
    participant G as ToolGateway
    participant R as DraftReconciler (no AI)
    participant D as DisbursementService
    E->>A: Upload invoice
    loop at most 12 tool calls, 8 turns, 120 s
        A->>L: System prompt, tools, results so far
        L->>G: Ask for a tool
        G->>G: Schema, mandate and limits, then log
        G-->>L: Result or refusal
    end
    G->>R: Compare the draft with the text, a second reader and past payments
    A-->>E: Draft, source lines, fields to check
    E->>D: Confirm, in the employee's own name
    D->>D: Same fraud rules, quorum and self-approval checks as any request
```

**E-invoices skip the model.** `XmlEInvoiceReader` finds UBL or CII data in an `.xml` file or inside a PDF, and the service proposes those values through the same `ToolGateway`, so limits, checks and log are the same. This works with `AGENT_MODE=off`. The rules are in `domain/einvoice.py`:

```mermaid
flowchart LR
    F["Uploaded file"] --> X{"E-invoice data?"}
    X -->|"XML file"| V["Values stated as data"]
    X -->|"PDF with XML"| V
    X -->|"no"| M["Model reads it<br/>(if turned on)"]
    X -->|"PDF with XML"| P["Text of the page"]
    V --> C["check_e_invoice (no AI)"]
    P --> C
    C --> E["Employee checks<br/>what does not match"]
```

**Local mode (`AGENT_MODE=local`).** Two unrelated readers look at the same page, and code compares them:

```mermaid
flowchart LR
    F["Scan, photo or PDF"] --> P["PaddleOCR-VL in Ollama<br/>page to text"]
    P --> V["NuExtract3 in Ollama<br/>proposes five values"]
    F --> O["RapidOCR or the PDF text layer<br/>gives plain text"]
    V --> C["Clean-up<br/>IBAN checksum, amount format"]
    C --> R["DraftReconciler (no AI)"]
    O --> R
    R --> E["Employee checks what does not match"]
```

The two readers matter: if the values were picked from the same text they are checked against, a misread digit would confirm itself.

The address of the model is fixed to `127.0.0.1` and so are the two model names, so an invoice cannot leave the computer by a configuration mistake.

---

## 4. End-to-End Full-IFRS / ISA Audit Workflow

```mermaid
flowchart LR
    S0["Step 0: Planning & Scoping<br/>(ISA 315 / 320 / 520)<br/>TB Integrity + OM/PM/CTT<br/>Flux + DSO/DIO/DPO"]
    S1["Step 1: Full-IFRS 12 Cycles<br/>(ISA 330 / IFRS)<br/>BS + P&L + Cash Flow<br/>12x6 Assertions Matrix<br/>Checklist + Submenu"]
    S2["Step 2: GL Risk Triage<br/>(ISA 240 / SAP GRC)<br/>HBOS + FTD Benford 10-99<br/>Co-Occurrence Graph<br/>0-100 Score + Whitelist"]
    S3["Step 3: ISA 530 Sampling<br/>& Large GL Ingestion<br/>Streaming .csv / .xlsx 50MB<br/>MUS + Stratification<br/>Search & Pagination"]
    S4["Step 4: Local OCR Vouching<br/>(ISA 500 — Zero-LLM)<br/>Spatial Bounding-Box Snips<br/>Batch MUS Auto-Matching<br/>DOC-MISMATCH Detection"]
    EV["Immutable Evidence Pack<br/>(SOX 404 / EU DORA)<br/>SHA-256 Hash-Chained DB<br/>JSON / CSV Workpapers"]

    S0 -->|"Inherits PM & CTT<br/>+ High-Risk Cycles"| S1
    S0 -->|"Inherits PM & CTT<br/>Materiality Filter"| S2
    S1 --> S3
    S2 --> S3
    S3 -->|"Selected MUS Docs"| S4
    S4 --> EV
    S1 --> EV
    S2 --> EV
```
