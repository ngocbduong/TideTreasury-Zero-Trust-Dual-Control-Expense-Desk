// Fonts are part of the build, so opening the app contacts no other server
import "@fontsource-variable/plus-jakarta-sans";
import "@fontsource-variable/jetbrains-mono";
import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import { treasuryApi } from "./services/treasuryApi.js";
import "./style.css";

/** The backend decides how people sign in. If it is down, the app opens and says so. */
async function chooseApp() {
  const health = await treasuryApi.health().catch(() => null);
  if (health?.auth_mode !== "tidecloak") return <App />;
  const [{ default: TideCloakApp }, adapter] = await Promise.all([
    import("./TideCloakApp.jsx"),
    fetch("/tidecloak.json").then((resp) => resp.json()),
  ]);
  // Strict: without proof of possession there is no sign-in at all
  const config = { ...adapter, dpopConfig: { mode: "strict", alg: "ES256" } };
  return <TideCloakApp config={config} />;
}

chooseApp().then((app) => {
  createRoot(document.getElementById("root")).render(<React.StrictMode>{app}</React.StrictMode>);
});
