import React from "react";

const SEVERITY_COLORS = {
  CRITICAL: { bg: "rgba(239, 68, 68, 0.14)", color: "var(--rose-text)", border: "rgba(239, 68, 68, 0.4)" },
  FAIL: { bg: "rgba(239, 68, 68, 0.14)", color: "var(--rose-text)", border: "rgba(239, 68, 68, 0.4)" },
  HIGH: { bg: "rgba(245, 158, 11, 0.14)", color: "var(--amber-accent)", border: "rgba(245, 158, 11, 0.4)" },
  WARNING: { bg: "rgba(245, 158, 11, 0.14)", color: "var(--amber-accent)", border: "rgba(245, 158, 11, 0.4)" },
  MEDIUM: { bg: "rgba(59, 130, 246, 0.14)", color: "var(--blue-text)", border: "rgba(59, 130, 246, 0.4)" },
  LOW: { bg: "rgba(16, 185, 129, 0.14)", color: "var(--emerald-accent)", border: "rgba(16, 185, 129, 0.4)" },
  PASS: { bg: "rgba(16, 185, 129, 0.14)", color: "var(--emerald-accent)", border: "rgba(16, 185, 129, 0.4)" },
  MATCHED: { bg: "rgba(16, 185, 129, 0.14)", color: "var(--emerald-accent)", border: "rgba(16, 185, 129, 0.4)" },
  MISMATCH: { bg: "rgba(239, 68, 68, 0.14)", color: "var(--rose-text)", border: "rgba(239, 68, 68, 0.4)" },
  MISSING_SUPPORT: { bg: "rgba(245, 158, 11, 0.14)", color: "var(--amber-accent)", border: "rgba(245, 158, 11, 0.4)" },
  NEEDS_REVIEW: { bg: "rgba(245, 158, 11, 0.14)", color: "var(--amber-accent)", border: "rgba(245, 158, 11, 0.4)" },
  NORMAL: { bg: "rgba(16, 185, 129, 0.10)", color: "var(--emerald-accent)", border: "rgba(16, 185, 129, 0.35)" },
  "N/A": { bg: "rgba(148, 163, 184, 0.12)", color: "#94a3b8", border: "rgba(148, 163, 184, 0.3)" },
  NOT_TESTED: { bg: "rgba(148, 163, 184, 0.12)", color: "#94a3b8", border: "rgba(148, 163, 184, 0.3)" },
};

export function SeverityBadge({ level, label }) {
  const s = SEVERITY_COLORS[level] || SEVERITY_COLORS.MEDIUM;
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: "999px",
        fontSize: "0.75rem",
        fontWeight: 700,
        backgroundColor: s.bg,
        color: s.color,
        border: `1px solid ${s.border}`,
      }}
    >
      {label || level}
    </span>
  );
}
