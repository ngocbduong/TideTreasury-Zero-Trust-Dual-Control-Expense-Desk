import React from "react";
import { NAV_SECTIONS } from "../navigation.js";

export function Sidebar({ activePage, onNavigate, counts }) {
  return (
    <nav className="sidebar" aria-label="Main">
      {NAV_SECTIONS.map((section) => (
        <div key={section.title} className="nav-section">
          <h2 className="nav-title">{section.title}</h2>
          {section.pages.map(({ id, label, icon: Icon, step }) => (
            <button
              key={id}
              className={`nav-item ${activePage === id ? "active" : ""}`}
              aria-current={activePage === id ? "page" : undefined}
              onClick={() => onNavigate(id)}
            >
              {Icon ? <Icon className="w-4 h-4" /> : <span className="nav-step">{step}</span>}
              <span>{label}</span>
              {counts[id] !== undefined && <span className="tab-count">{counts[id]}</span>}
            </button>
          ))}
        </div>
      ))}
    </nav>
  );
}
