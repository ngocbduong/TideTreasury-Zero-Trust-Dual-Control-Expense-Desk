// Headless Custom Hook for Auditor Workspace (state + API orchestration, zero UI markup)

import { useState, useCallback } from "react";
import { SAMPLE_SAP_JOURNAL_CSV } from "../models/auditSamples.js";
import { treasuryApi } from "../services/treasuryApi.js";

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
  const [vouchForm, setVouchForm] = useState({
    docNumber: "BKPF-0001",
    amount: "50000",
    date: "2026-12-30",
    iban: "NL91ABNA0417164300",
  });
  const [batchVouchingReport, setBatchVouchingReport] = useState(null);
  const [sampleSize, setSampleSize] = useState(5);

  /** Shows progress while the task runs, and its error if it fails. */
  const run = useCallback(async (task) => {
    setLoading(true);
    setError(null);
    try {
      await task();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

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
      await run(async () => {
        const res = await treasuryApi.runAnalyticalReview(csvText, benchmark, pctThreshold, actorId);
        setPlanningReport(res);
      });
    },
    [actorId, benchmark, pctThreshold]
  );

  const runCycleAudit = useCallback(
    async (csvText) => {
      await run(async () => {
        const res = await treasuryApi.runCycleAudit(
          csvText,
          activePM,
          activeCTT,
          fiscalYearEnd,
          selectedCycles,
          actorId
        );
        setCycleReport(res);
      });
    },
    [actorId, activePM, activeCTT, fiscalYearEnd, selectedCycles]
  );

  const runSodScan = useCallback(
    async (csvText) => {
      await run(async () => {
        const res = await treasuryApi.scanSapSod(csvText, actorId);
        setSodReport(res);
      });
    },
    [actorId]
  );

  const runJournalSuite = useCallback(
    async (csvText) => {
      setLastJournalCsv(csvText);
      await run(async () => {
        const [jet, mus, pats] = await Promise.all([
          treasuryApi.scanJournalEntries(csvText, activePM, activeCTT, actorId),
          treasuryApi.runAuditSampling(csvText, sampleSize, actorId),
          treasuryApi.listExpectedPatterns(actorId),
        ]);
        setJetReport(jet);
        setSamplingReport(mus);
        setExpectedPatterns(pats);
      });
    },
    [actorId, sampleSize, activePM, activeCTT]
  );

  const markAsExpectedPattern = useCallback(
    async (userId, vendorOrAccount) => {
      await run(async () => {
        await treasuryApi.addExpectedPattern(
          "USER_ACCOUNT",
          `${userId}|${vendorOrAccount}`,
          "Marked as recurring legitimate pattern by auditor",
          actorId
        );
        await runJournalSuite(lastJournalCsv);
      });
    },
    [actorId, lastJournalCsv, runJournalSuite]
  );

  const removeExpectedPattern = useCallback(
    async (patternId) => {
      await run(async () => {
        await treasuryApi.deleteExpectedPattern(patternId, actorId);
        await runJournalSuite(lastJournalCsv);
      });
    },
    [actorId, lastJournalCsv, runJournalSuite]
  );

  const handleFileUpload = useCallback(
    async (file, mode) => {
      if (!file) return;
      await run(async () => {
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
      });
    },
    [actorId, benchmark, pctThreshold, activePM, activeCTT, fiscalYearEnd, selectedCycles, sampleSize]
  );

  const runVouching = useCallback(
    async (params) => {
      if (params.file && params.file.type?.startsWith("image/")) {
        setVouchPreviewUrl(URL.createObjectURL(params.file));
      } else {
        setVouchPreviewUrl(null);
      }
      await run(async () => {
        const res = await treasuryApi.vouchDocument(params, actorId);
        setVouchingReport(res);
      });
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
              { doc_number: "BKPF-0001", amount: 50000, posting_date: "2026-11-14", iban: "NL91ABNA0417164300" },
              { doc_number: "BKPF-0004", amount: 8123.45, posting_date: "2026-11-17", iban: "DE89370400440532013000" },
              { doc_number: "BKPF-0009", amount: 8340.5, posting_date: "2026-11-17" },
            ];
      await run(async () => {
        const res = await treasuryApi.vouchBatchDocuments(samples, files, actorId);
        setBatchVouchingReport(res);
        if (res.results?.length > 0) {
          setVouchPreviewUrl(null);
          setVouchingReport(res.results[0]);
        }
      });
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
      ["COMMERCIAL INVOICE\nInvoice No: BKPF-0004\nDate: 2026-11-17\nIBAN: DE89370400440532013000\nGrand Total: EUR 8,123.45\n"],
      "inv_bkpf_0004.txt",
      { type: "text/plain" }
    );
    await runBatchVouching([f1, f2]);
  }, [runBatchVouching]);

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
    vouchForm,
    setVouchForm,
    batchVouchingReport,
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
  };
}
