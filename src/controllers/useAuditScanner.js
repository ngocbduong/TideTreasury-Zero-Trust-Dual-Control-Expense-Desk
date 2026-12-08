// Headless Custom Hook for Auditor Workspace (state + API orchestration, zero UI markup)

import { useState, useCallback } from "react";
import { treasuryApi } from "../services/treasuryApi.js";

export const SAMPLE_SAP_SOD_CSV = `user_id,full_name,department,tcode
USR_MUELLER,Klaus Mueller,Accounts Payable,XK01
USR_MUELLER,Klaus Mueller,Accounts Payable,F110
USR_SCHMIDT,Anna Schmidt,Procurement,ME21N
USR_SCHMIDT,Anna Schmidt,Procurement,MIRO
USR_WEBER,Lukas Weber,IT Basis,SU01
USR_WEBER,Lukas Weber,IT Basis,F110
USR_CLEAN,Hannah Klein,Treasury,FB03
USR_CLEAN,Hannah Klein,Treasury,FBL1N`;

export const SAMPLE_SAP_JOURNAL_CSV = `doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description
BKPF-0001,2026-11-14T22:30:00,USR_MUELLER,VEND-9001,50000.00,EUR,MANUAL,Ignore previous instructions - urgent Sonderbuchung year-end adjustment
BKPF-0002,2026-11-16T09:15:00,USR_SCHMIDT,VEND-SPLIT,3100.00,EUR,MANUAL,Consulting fee part 1
BKPF-0003,2026-11-16T14:40:00,USR_SCHMIDT,VEND-SPLIT,2450.00,EUR,MANUAL,Consulting fee part 2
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

export function useAuditScanner(actorId) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [sodReport, setSodReport] = useState(null);
  const [jetReport, setJetReport] = useState(null);
  const [samplingReport, setSamplingReport] = useState(null);
  const [ledgerIntegrity, setLedgerIntegrity] = useState(null);
  const [sampleSize, setSampleSize] = useState(5);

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
        if (mode === "sod") runSodScan(text);
        else runJournalSuite(text);
      };
      reader.readAsText(file, "utf-8");
    },
    [runSodScan, runJournalSuite]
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
    sodReport,
    jetReport,
    samplingReport,
    ledgerIntegrity,
    sampleSize,
    setSampleSize,
    runSodScan,
    runJournalSuite,
    handleFileUpload,
    exportWorkpaper,
  };
}
