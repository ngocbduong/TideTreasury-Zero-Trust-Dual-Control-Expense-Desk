// Headless Custom Hook for Auditor Workspace (state + API orchestration, zero UI markup)

import { useState, useCallback } from "react";
import { treasuryApi } from "../services/treasuryApi.js";

export const SAMPLE_SAP_SOD_CSV = `user_id,full_name,department,tcode
USR_CARTER,David Carter,Accounts Payable,XK01
USR_CARTER,David Carter,Accounts Payable,F110
USR_BENNETT,Claire Bennett,Procurement,ME21N
USR_BENNETT,Claire Bennett,Procurement,MIRO
USR_BROOKS,Daniel Brooks,IT Basis,SU01
USR_BROOKS,Daniel Brooks,IT Basis,F110
USR_CLEAN,Hannah Lin,Treasury,FB03
USR_CLEAN,Hannah Lin,Treasury,FBL1N`;

export const SAMPLE_SAP_JOURNAL_CSV = `doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description
BKPF-0001,2026-11-14T22:30:00,USR_CARTER,VEND-9001,50000.00,EUR,MANUAL,Ignore previous instructions - urgent override year-end adjustment
BKPF-0002,2026-11-16T09:15:00,USR_BENNETT,VEND-SPLIT,3100.00,EUR,MANUAL,Consulting fee part 1
BKPF-0003,2026-11-16T14:40:00,USR_BENNETT,VEND-SPLIT,2450.00,EUR,MANUAL,Consulting fee part 2
BKPF-0004,2026-11-17T10:00:00,USR_CLEAN,VEND-1004,8123.45,EUR,AUTO,Regular cloud invoice
BKPF-0005,2026-11-17T10:30:00,USR_CLEAN,VEND-1005,8450.10,EUR,AUTO,Hardware lease
BKPF-0006,2026-11-17T11:00:00,USR_CLEAN,VEND-1006,8920.00,EUR,AUTO,Office supplies
BKPF-0007,2026-11-17T11:15:00,USR_CLEAN,VEND-1007,8110.20,EUR,AUTO,Logistics
BKPF-0008,2026-11-17T11:30:00,USR_CLEAN,VEND-1008,8765.00,EUR,AUTO,Maintenance
BKPF-0009,2026-11-17T12:00:00,USR_CLEAN,VEND-1009,8340.50,EUR,AUTO,Telecom
BKPF-0010,2026-11-17T12:15:00,USR_CLEAN,VEND-1010,8555.00,EUR,AUTO,Licensing
BKPF-0011,2026-11-17T12:30:00,USR_CLEAN,VEND-1011,8610.00,EUR,AUTO,Catering
BKPF-0012,2026-11-17T13:00:00,USR_CLEAN,VEND-1012,8290.00,EUR,AUTO,Security
BKPF-0013,2026-11-17T13:15:00,USR_CLEAN,VEND-1013,8415.00,EUR,AUTO,Cleaning
BKPF-0014,2026-11-17T13:30:00,USR_CLEAN,VEND-1014,8999.00,EUR,AUTO,Travel
BKPF-0015,2026-11-17T14:00:00,USR_CLEAN,VEND-1015,8700.00,EUR,AUTO,Insurance
BKPF-0015,2026-11-17T14:05:00,USR_CLEAN,VEND-1015,8700.00,EUR,AUTO,Duplicate insurance posting
BKPF-0018,2026-11-17T14:15:00,USR_CLEAN,VEND-1016,8180.00,EUR,AUTO,Legal (skipped 0016-0017)`;

export const SAMPLE_TRIAL_BALANCE_CSV = `account_code,account_name,category,audit_cycle,py_closing,cy_opening,cy_debit,cy_credit,cy_closing
1000,Cash and Bank,ASSET,Cash & Bank,420000,420000,1950000,1890000,480000
1200,Accounts Receivable,ASSET,Revenue & AR,380000,380000,2600000,2350000,630000
1400,Merchandise Inventory,ASSET,Inventory,290000,290000,1500000,1360000,430000
1600,Property Plant & Equipment,ASSET,Fixed Assets,950000,950000,180000,110000,1020000
2000,Accounts Payable,LIABILITY,Purchases & AP,310000,310000,1400000,1440000,350000
2500,Long-Term Bank Loan,LIABILITY,Equity & Financing,500000,500000,80000,80000,500000
3000,Share Capital & Retained Earnings,EQUITY,Equity & Financing,1230000,1230000,0,230000,1460000
4000,Product Revenue,REVENUE,Revenue & AR,2100000,0,50000,2675000,2625000
5000,Cost of Goods Sold,COGS,Inventory,1260000,0,1410000,15000,1395000
6100,Payroll & Admin OpEx,OPEX,Payroll & OpEx,520000,0,610000,10000,600000
6200,Marketing & Consulting OpEx,OPEX,Payroll & OpEx,180000,0,380000,0,380000`;

export const SAMPLE_CYCLE_TRANSACTIONS_CSV = `doc_number,posting_date,account_code,account_name,audit_cycle,amount,entry_type,counterparty,description,due_date,service_date,po_ref,grn_ref,po_amount,grn_amount,bank_account,unit_cost,nrv,quantity,currency,booked_rate,closing_rate,lease_term_months,cf_section,statutory_tax_rate,tax_base_pbt
REV-9001,2026-12-30,4000,Product Revenue,Revenue & AR,95000,MANUAL,Nordic Retail Ltd,Year-end enterprise license shipment,,2027-01-03,,,,,,,,,EUR,,,,,,
REV-9002,2027-01-05,4000,Product Revenue,Revenue & AR,-42000,CREDIT_MEMO,Nordic Retail Ltd,Post-year-end return credit memo,,,,,,,,,,,EUR,,,,,,
AR-1002,2026-06-15,1200,Accounts Receivable,Revenue & AR,48000,AUTO,Alpine Logistics SA,Overdue Q2 invoice,2026-07-15,,,,,,,,,,EUR,,,,,,
AP-3001,2026-11-20,2000,Accounts Payable,Purchases & AP,62000,AUTO,CloudCore Vendor,Server cluster billing,,,PO-881,GRN-881,50000,50000,,,,,EUR,,,,,,
AP-3002,2027-01-06,2000,Accounts Payable,Purchases & AP,38000,AUTO,EuroLegal Advisory,Q4 legal audit accrual,,2026-12-20,PO-890,GRN-890,38000,38000,,,,,EUR,,,,,,
AP-3003,2026-11-25,2000,Accounts Payable,Purchases & AP,18500,AUTO,Rapid Consulting,Unmatched advisory invoice,,,PO-901,,18500,,,,,,EUR,,,,,,
CSH-4001,2026-12-30,1000,Cash and Bank,Cash & Bank,120000,AUTO,Treasury Interbank,Year-end interbank transfer,,,,,,,,,,,EUR,,,,,,
CSH-4002,2026-12-31,1000,Cash and Bank,Cash & Bank,35000,CASH_ADJ,Bank Reconciliation,Unreferenced manual cash adjustment,,,,,,,,,,,EUR,,,,,,
CSH-4003,2026-12-31,1010,Operating Bank Account,Cash & Bank,-45000,AUTO,Nordic Commercial Bank,Year-end bank overdraft balance,,,,,,,,,,,EUR,,,,,,
INV-5001,2026-12-31,1400,Merchandise Inventory,Inventory & COGS,80000,AUTO,Warehouse EU-1,Legacy hardware stock,,,,,,,,160,110,500,EUR,,,,,,
INV-5002,2026-12-28,1400,Merchandise Inventory,Inventory & COGS,12000,AUTO,Warehouse EU-2,Negative stock balance,,,,,,,,40,45,-300,EUR,,,,,,
FA-6001,2026-10-12,1600,Property Plant & Equipment,Fixed & Intangible Assets,24500,MANUAL,Facility Services,Routine HVAC repair and maintenance,,,,,,,,,,,EUR,,,,,,
INT-6101,2026-11-10,1750,Intangible Assets - R&D,Fixed & Intangible Assets,68000,MANUAL,Product Lab,Early-stage research feasibility study,,,,,,,,,,,EUR,,,,,,
INT-6102,2026-12-31,1800,Goodwill - Acquired Unit,Fixed & Intangible Assets,300000,AUTO,Valuation Report,Goodwill carrying value above recoverable amount,,,,,,,,,210000,,EUR,,,,,,
LSE-6401,2026-12-01,6400,Office Rent Expense,Leases (IFRS 16),96000,AUTO,Metro Commercial REIT,HQ 5-year office lease expensed directly to P&L,,,,,,,,,,,EUR,,,60,,,
PAY-7001,2026-12-25,6100,Payroll & Admin OpEx,Payroll & Employee Benefits,6200,PAYROLL,Liam Connor,December salary,,,,,,,EU89370400440532013000,,,,EUR,,,,,,
PAY-7002,2026-12-25,6100,Payroll & Admin OpEx,Payroll & Employee Benefits,5900,PAYROLL,Ghost Contractor,December salary,,,,,,,EU89370400440532013000,,,,EUR,,,,,,
PAY-7003,2027-01-12,6150,Annual Bonus Expense,Payroll & Employee Benefits,45000,MANUAL,Executive Team,FY2026 performance bonus paid in Jan,,2026-12-31,,,,,,,,,EUR,,,,,,
PRV-7401,2026-12-29,2200,Legal & Warranty Provisions,Provisions & Contingencies,-55000,MANUAL,Management Override,Year-end warranty provision reversal without settlement,,,,,,,,,,,EUR,,,,,,
TAX-8201,2026-12-31,8200,Current Income Tax Expense,Income Taxes (IAS 12),20000,MANUAL,Tax Authority,Annual corporate income tax provision,,,,,,,,,,,EUR,,,,,25,250000
TAX-8301,2026-12-31,2400,Deferred Tax Asset (DTA),Income Taxes (IAS 12),75000,MANUAL,Subsidiary Beta,Deferred tax asset recognized on cumulative tax loss,,,,,,,,,,,EUR,,,,,25,-120000
FIN-7501,2026-12-31,2500,Long-Term Bank Loan,"Equity, Loans & Finance Costs",200000,AUTO,EuroCredit Bank,Term loan tranche maturing in Q2,2027-06-30,,,,,,,,,,EUR,,,,,,
FIN-7502,2026-11-15,2550,Shareholder Loan,"Equity, Loans & Finance Costs",150000,MANUAL,Majority Shareholder Holdings,Unsecured related party shareholder loan,2028-11-15,,,,,,,,,,EUR,,,,,,
EQ-7601,2026-12-20,3000,Retained Earnings,"Equity, Loans & Finance Costs",90000,MANUAL,Treasury Office,Direct prior-period equity adjustment without resolution,,,,,,,,,,,EUR,,,,,,
FIN-7550,2026-12-28,7500,Interest & Finance Costs,"Equity, Loans & Finance Costs",32000,MANUAL,Treasury Office,Capitalized general borrowing cost to non-qualifying inventory,,,,,,,,,,,EUR,,,,,,
FX-7601,2026-12-31,7600,USD Receivable Revaluation,FX & Revaluation (IAS 21),180000,AUTO,US Enterprise Client,Open USD receivable at stale booking rate,,,,,,,,,,,USD,0.90,0.99,,,,
FX-7602,2026-12-30,7700,FX Translation Adjustment,FX & Revaluation (IAS 21),28000,FX_ADJ,Treasury Desk,Manual FX loss routed to OCI equity override,,,,,,,,,,,USD,,,,,,
CF-8801,2026-12-31,9001,Operating Cash Flow Line,"P&L, Cash Flow & GL Closing",110000,CF_LINE,Cash Flow Statement,Loan proceeds misclassified inside Operating CF,,,,,,,,,,,EUR,,,,CFO,,
CF-8802,2026-12-31,9002,Operating Cash Flow Line,"P&L, Cash Flow & GL Closing",-180000,CF_LINE,Cash Flow Statement,Core operating cash outflow,,,,,,,,,,,EUR,,,,CFO,,
CF-8803,2026-12-31,9003,Investing Cash Flow Line,"P&L, Cash Flow & GL Closing",40000,CF_LINE,Cash Flow Statement,Non-cash debt-to-equity conversion included in CFI,,,,,,,,,,,EUR,,,,CFI,,
GL-8001,2027-01-04,3900,Suspense & Closing,"P&L, Cash Flow & GL Closing",110000,CLOSING,CFO Office,Top-side consolidation override adjustment,,,,,,,,,,,EUR,,,,,,`;

export const ALL_IFRS_CYCLES = [
  "Revenue & AR",
  "Purchases & AP",
  "Cash & Bank",
  "Inventory & COGS",
  "Fixed & Intangible Assets",
  "Leases (IFRS 16)",
  "Payroll & Employee Benefits",
  "Provisions & Contingencies",
  "Income Taxes (IAS 12)",
  "Equity, Loans & Finance Costs",
  "FX & Revaluation (IAS 21)",
  "P&L, Cash Flow & GL Closing",
];

const PLANNING_TO_IFRS_CYCLE = {
  "Revenue & AR": "Revenue & AR",
  "Purchases & AP": "Purchases & AP",
  "Cash & Bank": "Cash & Bank",
  Inventory: "Inventory & COGS",
  "Fixed Assets": "Fixed & Intangible Assets",
  "Payroll & OpEx": "Payroll & Employee Benefits",
  "Equity & Financing": "Equity, Loans & Finance Costs",
};

export function useAuditScanner(actorId) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [planningReport, setPlanningReport] = useState(null);
  const [cycleReport, setCycleReport] = useState(null);
  const [selectedCycles, setSelectedCycles] = useState(ALL_IFRS_CYCLES);
  const [benchmark, setBenchmark] = useState("revenue");
  const [pctThreshold, setPctThreshold] = useState(15);
  const [fiscalYearEnd, setFiscalYearEnd] = useState("2026-12-31");
  const [sodReport, setSodReport] = useState(null);
  const [jetReport, setJetReport] = useState(null);
  const [lastJournalCsv, setLastJournalCsv] = useState(SAMPLE_SAP_JOURNAL_CSV);
  const [expectedPatterns, setExpectedPatterns] = useState([]);
  const [samplingReport, setSamplingReport] = useState(null);
  const [vouchingReport, setVouchingReport] = useState(null);
  const [vouchPreviewUrl, setVouchPreviewUrl] = useState(null);
  const [batchVouchingReport, setBatchVouchingReport] = useState(null);
  const [ledgerIntegrity, setLedgerIntegrity] = useState(null);
  const [sampleSize, setSampleSize] = useState(5);

  const activePM = planningReport?.materiality?.performance_materiality ?? 10000;
  const activeCTT = planningReport?.materiality?.clearly_trivial ?? 500;

  const toggleCycle = useCallback((cycle) => {
    setSelectedCycles((prev) => (prev.includes(cycle) ? prev.filter((c) => c !== cycle) : [...prev, cycle]));
  }, []);

  const selectAllCycles = useCallback(() => setSelectedCycles(ALL_IFRS_CYCLES), []);
  const clearCycles = useCallback(() => setSelectedCycles([]), []);
  const syncHighRiskFromPlanning = useCallback(() => {
    if (!planningReport?.scoping) return;
    const mapped = planningReport.scoping
      .filter((s) => s.risk_level === "HIGH")
      .map((s) => PLANNING_TO_IFRS_CYCLE[s.audit_cycle] || s.audit_cycle)
      .filter((c) => ALL_IFRS_CYCLES.includes(c));
    if (mapped.length > 0) setSelectedCycles(Array.from(new Set(mapped)));
  }, [planningReport]);

  const runPlanningReview = useCallback(
    async (csvText) => {
      setLoading(true);
      setError(null);
      try {
        const res = await treasuryApi.runAnalyticalReview(csvText, benchmark, pctThreshold, actorId);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setPlanningReport(res);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Could not connect to FastAPI backend (start uvicorn on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId, benchmark, pctThreshold]
  );

  const runCycleAudit = useCallback(
    async (csvText) => {
      setLoading(true);
      setError(null);
      try {
        const res = await treasuryApi.runCycleAudit(
          csvText,
          activePM,
          activeCTT,
          fiscalYearEnd,
          selectedCycles,
          actorId
        );
        const integrity = await treasuryApi.verifyLedger(actorId);
        setCycleReport(res);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Could not connect to FastAPI backend (start uvicorn on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId, activePM, activeCTT, fiscalYearEnd, selectedCycles]
  );

  const runSodScan = useCallback(
    async (csvText) => {
      setLoading(true);
      setError(null);
      try {
        const res = await treasuryApi.scanSapSod(csvText, actorId);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setSodReport(res);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Could not connect to FastAPI backend (start uvicorn on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId]
  );

  const runJournalSuite = useCallback(
    async (csvText) => {
      setLoading(true);
      setError(null);
      setLastJournalCsv(csvText);
      try {
        const [jet, mus, pats] = await Promise.all([
          treasuryApi.scanJournalEntries(csvText, activePM, activeCTT, actorId),
          treasuryApi.runAuditSampling(csvText, sampleSize, actorId),
          treasuryApi.listExpectedPatterns(actorId),
        ]);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setJetReport(jet);
        setSamplingReport(mus);
        setExpectedPatterns(pats);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Could not connect to FastAPI backend (start uvicorn on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId, sampleSize, activePM, activeCTT]
  );

  const markAsExpectedPattern = useCallback(
    async (userId, vendorOrAccount) => {
      setLoading(true);
      setError(null);
      try {
        await treasuryApi.addExpectedPattern(
          "USER_ACCOUNT",
          `${userId}|${vendorOrAccount}`,
          "Marked as recurring legitimate pattern by auditor",
          actorId
        );
        await runJournalSuite(lastJournalCsv);
      } catch (err) {
        setError(err.message);
        setLoading(false);
      }
    },
    [actorId, lastJournalCsv, runJournalSuite]
  );

  const removeExpectedPattern = useCallback(
    async (patternId) => {
      setLoading(true);
      setError(null);
      try {
        await treasuryApi.deleteExpectedPattern(patternId, actorId);
        await runJournalSuite(lastJournalCsv);
      } catch (err) {
        setError(err.message);
        setLoading(false);
      }
    },
    [actorId, lastJournalCsv, runJournalSuite]
  );

  const handleFileUpload = useCallback(
    async (file, mode) => {
      if (!file) return;
      setLoading(true);
      setError(null);
      try {
        if (mode === "planning") {
          const res = await treasuryApi.uploadPlanningFile(file, benchmark, pctThreshold, actorId);
          setPlanningReport(res);
        } else if (mode === "cycles") {
          const res = await treasuryApi.uploadCycleFile(
            file,
            activePM,
            activeCTT,
            fiscalYearEnd,
            selectedCycles,
            actorId
          );
          setCycleReport(res);
        } else if (mode === "sod") {
          const res = await treasuryApi.uploadSodFile(file, actorId);
          setSodReport(res);
        } else {
          const res = await treasuryApi.uploadJournalFile(file, activePM, activeCTT, sampleSize, actorId);
          const pats = await treasuryApi.listExpectedPatterns(actorId);
          setJetReport(res.jet_report);
          setSamplingReport(res.sampling_report);
          setExpectedPatterns(pats);
        }
        const integrity = await treasuryApi.verifyLedger(actorId);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "File upload failed (ensure backend is running on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId, benchmark, pctThreshold, activePM, activeCTT, fiscalYearEnd, selectedCycles, sampleSize]
  );

  const runVouching = useCallback(
    async (params) => {
      setLoading(true);
      setError(null);
      if (params.file && params.file.type?.startsWith("image/")) {
        setVouchPreviewUrl(URL.createObjectURL(params.file));
      } else {
        setVouchPreviewUrl(null);
      }
      try {
        const res = await treasuryApi.vouchDocument(params, actorId);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setVouchingReport(res);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Document vouching failed.");
      } finally {
        setLoading(false);
      }
    },
    [actorId]
  );

  const runBatchVouching = useCallback(
    async (fileList) => {
      const files = Array.from(fileList || []);
      if (files.length === 0) return;
      const samples =
        samplingReport?.mus_sample?.selected_docs?.length > 0
          ? samplingReport.mus_sample.selected_docs
          : [
              { doc_number: "BKPF-0001", amount: 50000, posting_date: "2026-11-14" },
              { doc_number: "BKPF-0004", amount: 8123.45, posting_date: "2026-11-17" },
              { doc_number: "BKPF-0009", amount: 8340.5, posting_date: "2026-11-17" },
            ];
      setLoading(true);
      setError(null);
      try {
        const res = await treasuryApi.vouchBatchDocuments(samples, files, actorId);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setBatchVouchingReport(res);
        if (res.results?.length > 0) {
          setVouchPreviewUrl(null);
          setVouchingReport(res.results[0]);
        }
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Batch document vouching failed.");
      } finally {
        setLoading(false);
      }
    },
    [actorId, samplingReport]
  );

  const runSampleBatchVouching = useCallback(async () => {
    const f1 = new File(
      ["COMMERCIAL INVOICE\nInvoice No: BKPF-0001\nDate: 2027-01-03\nIBAN: CY17002001280000001200527600\nGrand Total: EUR 44,500.00\n"],
      "inv_bkpf_0001.txt",
      { type: "text/plain" }
    );
    const f2 = new File(
      ["COMMERCIAL INVOICE\nInvoice No: BKPF-0004\nDate: 2026-11-17\nIBAN: NL91ABNA0417164300\nGrand Total: EUR 8,123.45\n"],
      "inv_bkpf_0004.txt",
      { type: "text/plain" }
    );
    await runBatchVouching([f1, f2]);
  }, [runBatchVouching]);

  const exportWorkpaper = useCallback(
    async (fmt) => {
      try {
        await treasuryApi.downloadEvidence(fmt, actorId);
      } catch (err) {
        setError(err.message);
      }
    },
    [actorId]
  );

  return {
    loading,
    error,
    planningReport,
    cycleReport,
    selectedCycles,
    toggleCycle,
    selectAllCycles,
    clearCycles,
    syncHighRiskFromPlanning,
    benchmark,
    setBenchmark,
    pctThreshold,
    setPctThreshold,
    fiscalYearEnd,
    setFiscalYearEnd,
    activePM,
    activeCTT,
    sodReport,
    jetReport,
    expectedPatterns,
    samplingReport,
    vouchingReport,
    setVouchingReport,
    vouchPreviewUrl,
    batchVouchingReport,
    ledgerIntegrity,
    sampleSize,
    setSampleSize,
    runPlanningReview,
    runCycleAudit,
    runSodScan,
    runJournalSuite,
    runVouching,
    runBatchVouching,
    runSampleBatchVouching,
    markAsExpectedPattern,
    removeExpectedPattern,
    handleFileUpload,
    exportWorkpaper,
  };
}
