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

export const SAMPLE_CYCLE_TRANSACTIONS_CSV = `doc_number,posting_date,account_code,account_name,audit_cycle,amount,entry_type,counterparty,description,due_date,service_date,po_ref,grn_ref,po_amount,grn_amount,bank_account,unit_cost,nrv,quantity
REV-9001,2026-12-30,4000,Product Revenue,Revenue & AR,95000,MANUAL,Nordic Retail Ltd,Year-end enterprise license shipment,,2027-01-03,,,,,,,,
REV-9002,2027-01-05,4000,Product Revenue,Revenue & AR,-42000,CREDIT_MEMO,Nordic Retail Ltd,Post-year-end return credit memo,,,,,,,,,,
AR-1002,2026-06-15,1200,Accounts Receivable,Revenue & AR,48000,AUTO,Alpine Logistics SA,Overdue Q2 invoice,2026-07-15,,,,,,,,,
AP-3001,2026-11-20,2000,Accounts Payable,Purchases & AP,62000,AUTO,CloudCore Vendor,Server cluster billing,,,PO-881,GRN-881,50000,50000,,,,
AP-3002,2027-01-06,2000,Accounts Payable,Purchases & AP,38000,AUTO,EuroLegal Advisory,Q4 legal audit accrual,,2026-12-20,PO-890,GRN-890,38000,38000,,,,
AP-3003,2026-11-25,2000,Accounts Payable,Purchases & AP,18500,AUTO,Rapid Consulting,Unmatched advisory invoice,,,PO-901,,18500,,,,,
CSH-4001,2026-12-30,1000,Cash and Bank,Cash & Bank,120000,AUTO,Treasury Interbank,Year-end interbank transfer,,,,,,,,,,,
CSH-4002,2026-12-31,1000,Cash and Bank,Cash & Bank,35000,CASH_ADJ,Bank Reconciliation,Unreferenced manual cash adjustment,,,,,,,,,,,
CSH-4003,2026-12-31,1010,Operating Bank Account,Cash & Bank,-45000,AUTO,Nordic Commercial Bank,Year-end bank overdraft balance,,,,,,,,,,,
INV-5001,2026-12-31,1400,Merchandise Inventory,Inventory,80000,AUTO,Warehouse EU-1,Legacy hardware stock,,,,,,,,160,110,500
INV-5002,2026-12-28,1400,Merchandise Inventory,Inventory,12000,AUTO,Warehouse EU-2,Negative stock balance,,,,,,,,40,45,-300
FA-6001,2026-10-12,1600,Property Plant & Equipment,Fixed Assets,24500,MANUAL,Facility Services,Routine HVAC repair and maintenance,,,,,,,,,,,
FA-6002,2026-09-01,1600,Property Plant & Equipment,Fixed Assets,85000,AUTO,Industrial Machinery,New CNC manufacturing press,,,,,,,,,,,
PAY-7001,2026-12-25,6100,Payroll & Admin OpEx,Payroll & OpEx,6200,PAYROLL,Liam Connor,December salary,,,,,,,EU89370400440532013000,,,
PAY-7002,2026-12-25,6100,Payroll & Admin OpEx,Payroll & OpEx,5900,PAYROLL,Ghost Contractor,December salary,,,,,,,EU89370400440532013000,,,
FIN-7501,2026-12-31,2500,Long-Term Bank Loan,Equity & Financing,200000,AUTO,EuroCredit Bank,Term loan tranche maturing in Q2,2027-06-30,,,,,,,,,
FIN-7502,2026-11-15,2550,Shareholder Loan,Equity & Financing,150000,MANUAL,Majority Shareholder Holdings,Unsecured related party shareholder loan,2028-11-15,,,,,,,,,
EQ-7601,2026-12-20,3000,Retained Earnings,Equity & Financing,90000,MANUAL,Treasury Office,Direct prior-period equity adjustment without resolution,,,,,,,,,,,
GL-8001,2027-01-04,3900,Suspense & Closing,GL Closing,110000,CLOSING,CFO Office,Top-side consolidation override adjustment,,,,,,,,,,,`;

export function useAuditScanner(actorId) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [planningReport, setPlanningReport] = useState(null);
  const [cycleReport, setCycleReport] = useState(null);
  const [benchmark, setBenchmark] = useState("revenue");
  const [pctThreshold, setPctThreshold] = useState(15);
  const [fiscalYearEnd, setFiscalYearEnd] = useState("2026-12-31");
  const [sodReport, setSodReport] = useState(null);
  const [jetReport, setJetReport] = useState(null);
  const [samplingReport, setSamplingReport] = useState(null);
  const [ledgerIntegrity, setLedgerIntegrity] = useState(null);
  const [sampleSize, setSampleSize] = useState(5);

  const activePM = planningReport?.materiality?.performance_materiality ?? 10000;
  const activeCTT = planningReport?.materiality?.clearly_trivial ?? 500;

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
        const res = await treasuryApi.runCycleAudit(csvText, activePM, activeCTT, fiscalYearEnd, actorId);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setCycleReport(res);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Could not connect to FastAPI backend (start uvicorn on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId, activePM, activeCTT, fiscalYearEnd]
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
      try {
        const [jet, mus] = await Promise.all([
          treasuryApi.scanJournalEntries(csvText, actorId),
          treasuryApi.runAuditSampling(csvText, sampleSize, actorId),
        ]);
        const integrity = await treasuryApi.verifyLedger(actorId);
        setJetReport(jet);
        setSamplingReport(mus);
        setLedgerIntegrity(integrity);
      } catch (err) {
        setError(err.message || "Could not connect to FastAPI backend (start uvicorn on port 8000).");
      } finally {
        setLoading(false);
      }
    },
    [actorId, sampleSize]
  );

  const handleFileUpload = useCallback(
    (file, mode) => {
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        const text = String(reader.result || "");
        if (mode === "planning") runPlanningReview(text);
        else if (mode === "cycles") runCycleAudit(text);
        else if (mode === "sod") runSodScan(text);
        else runJournalSuite(text);
      };
      reader.readAsText(file, "utf-8");
    },
    [runPlanningReview, runCycleAudit, runSodScan, runJournalSuite]
  );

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
    samplingReport,
    ledgerIntegrity,
    sampleSize,
    setSampleSize,
    runPlanningReview,
    runCycleAudit,
    runSodScan,
    runJournalSuite,
    handleFileUpload,
    exportWorkpaper,
  };
}
