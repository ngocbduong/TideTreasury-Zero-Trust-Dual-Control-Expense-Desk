import React from "react";

const snipClass = (snip) => (snip.status === "MISMATCH" ? "snip-error" : "snip-ok");

/** The invoice with every checked field marked by a number, and the values listed below it. */
export function SnipPreview({ report, imageUrl }) {
  const snips = report.snips || [];
  const lines = (report.extracted.raw_text_preview || "No document preview available.").split("\n");

  return (
    <>
      {imageUrl && report.ocr_engine !== "local-rapidocr-onnx" && (
        <p className="section-note">Box positions are approximate: this reader returns text without coordinates.</p>
      )}
      <div className="snip-canvas">
        {imageUrl ? (
          <div className="snip-image">
            <img src={imageUrl} alt="Uploaded invoice" />
            {snips.map((snip, i) => {
              const [x, y, w, h] = snip.bbox;
              return (
                <div
                  key={snip.field_name}
                  className={`snip-box ${snipClass(snip)}`}
                  style={{ left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }}
                >
                  <span className="snip-number">{i + 1}</span>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="snip-text">
            {lines.map((line, lineIndex) => {
              const found = snips.map((snip, i) => ({ snip, number: i + 1 })).filter(({ snip }) => snip.source_text && snip.source_text === line.trim());
              const tone = found.some(({ snip }) => snip.status === "MISMATCH") ? "snip-error" : "snip-ok";
              return (
                <div key={lineIndex} className={found.length ? `snip-line ${tone}` : "snip-line"}>
                  <span>{line}</span>
                  {found.map(({ number }) => <span key={number} className="snip-number">{number}</span>)}
                </div>
              );
            })}
          </div>
        )}
      </div>
      {snips.length > 0 && (
        <ol className="snip-list">
          {snips.map((snip, i) => (
            <li key={snip.field_name} className={snipClass(snip)}>
              <span className="snip-number">{i + 1}</span>
              <span>{snip.field_name}</span>
              <code>{snip.value}</code>
              <span className="snip-status">
                {snip.status === "MISMATCH" && "Mismatch, "}read with {Math.round(snip.confidence * 100)}% confidence
              </span>
            </li>
          ))}
        </ol>
      )}
    </>
  );
}
