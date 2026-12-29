import React from "react";

/** Text read from an invoice, highlighting the lines that support the payment values and those that contradict them. */
export function InvoiceText({ text, usedLines, warnLines = [] }) {
  return (
    <ol className="invoice-lines">
      {text.trimEnd().split(/\r\n|\r|\n/).map((line, i) => (
        <li key={i} className={warnLines.includes(i + 1) ? "warn" : usedLines.has(i + 1) ? "used" : undefined}>
          <span>{i + 1}</span>
          <span>{line}</span>
        </li>
      ))}
    </ol>
  );
}
