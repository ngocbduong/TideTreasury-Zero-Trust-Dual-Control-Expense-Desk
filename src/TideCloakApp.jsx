// Shown instead of the demo identity switcher when the backend runs with AUTH_MODE=tidecloak.

import React, { useEffect, useState } from "react";
import { TideCloakContextProvider, useTideCloak } from "@tidecloak/react";
import App from "./App.jsx";
import { startTideSession } from "./services/session.js";
import { treasuryApi } from "./services/treasuryApi.js";

const CALLBACK_PATH = "/auth/redirect"; // the only return address the realm allows

function Notice({ title, children }) {
  return (
    <main className="signin-screen">
      <section className="card page-section">
        <h1>{title}</h1>
        {children}
      </section>
    </main>
  );
}

function SignedInApp() {
  const { isInitializing, initError, authenticated, IAMService } = useTideCloak();
  const [me, setMe] = useState(null);
  const [error, setError] = useState(null);
  const redirect = { redirectUri: window.location.origin + CALLBACK_PATH };
  const signOut = () => IAMService.doLogout(redirect);

  useEffect(() => {
    if (isInitializing) return;
    if (window.location.pathname === CALLBACK_PATH) window.history.replaceState(null, "", "/");
    if (!authenticated) return;
    startTideSession(IAMService);
    treasuryApi.me().then(setMe, (err) => setError(err.message));
  }, [isInitializing, authenticated, IAMService]);

  if (initError) {
    return (
      <Notice title="Sign-in is not available">
        <p>TideCloak did not answer. Check that it is running on port 8080, then reload.</p>
        <p className="mono">{initError.message}</p>
      </Notice>
    );
  }
  if (isInitializing) return <Notice title="Checking your sign-in..." />;
  if (!authenticated) {
    return (
      <Notice title="TideTreasury">
        <p>Sign in to see and approve payments.</p>
        <button className="btn btn-primary" onClick={() => IAMService.doLogin(redirect)}>Sign in with TideCloak</button>
      </Notice>
    );
  }
  if (error) {
    return (
      <Notice title="You cannot use TideTreasury yet">
        <p>{error}</p>
        <button className="btn btn-secondary" onClick={signOut}>Sign out</button>
      </Notice>
    );
  }
  return me ? <App signedInId={me.id} onSignOut={signOut} /> : <Notice title="Loading your account..." />;
}

export default function TideCloakApp({ config }) {
  return (
    <TideCloakContextProvider config={config}>
      <SignedInApp />
    </TideCloakContextProvider>
  );
}
