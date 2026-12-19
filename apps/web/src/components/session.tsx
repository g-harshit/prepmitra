"use client";

import type { PublicConfig, User } from "@prepmitra/api-client";
import { ApiError } from "@prepmitra/api-client";
import Link from "next/link";
import Script from "next/script";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

import { api, errorMessage } from "@/lib/api";

interface SessionValue {
  user: User;
  config: PublicConfig;
  setUser: (user: User) => void;
}

const SessionContext = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside <SessionGate>");
  return value;
}

type GoogleAccounts = {
  accounts: {
    id: {
      initialize: (options: { client_id: string; callback: (r: { credential: string }) => void }) => void;
      renderButton: (element: HTMLElement, options: Record<string, unknown>) => void;
    };
  };
};

function GoogleButton({ clientId, onCredential }: { clientId: string; onCredential: (c: string) => void }) {
  const holder = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const google = (window as unknown as { google?: GoogleAccounts }).google;
    if (!ready || !google || !holder.current) return;
    google.accounts.id.initialize({ client_id: clientId, callback: (r) => onCredential(r.credential) });
    google.accounts.id.renderButton(holder.current, { theme: "outline", size: "large", text: "signin_with" });
  }, [ready, clientId, onCredential]);

  return (
    <>
      <Script src="https://accounts.google.com/gsi/client" onReady={() => setReady(true)} />
      <div ref={holder} />
    </>
  );
}

function SignIn({ config, onSignedIn }: { config: PublicConfig; onSignedIn: (user: User) => void }) {
  const [error, setError] = useState<string | null>(null);

  const withGoogle = useCallback(
    (credential: string) => {
      api.signInWithGoogle(credential).then(onSignedIn, (e) => setError(errorMessage(e)));
    },
    [onSignedIn],
  );

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-4">
      <div>
        <h1 className="text-2xl font-semibold">PrepMitra</h1>
        <p className="hint mt-2">
          Upload a mock test and see which topics and question types cost you marks.
        </p>
      </div>
      <div className="card flex flex-col gap-4">
        <h2 className="font-medium">Sign in</h2>
        {config.google_client_id ? (
          <GoogleButton clientId={config.google_client_id} onCredential={withGoogle} />
        ) : (
          !config.dev_login && (
            <p className="hint">Google sign-in is not set up on this server yet.</p>
          )
        )}
        {config.dev_login && (
          <div className="flex flex-col gap-2">
            <button
              className="btn"
              onClick={() => api.signInForDevelopment().then(onSignedIn, (e) => setError(errorMessage(e)))}
            >
              Continue as local developer
            </button>
            <p className="hint text-xs">Shown because AUTH_DEV_LOGIN is on. Never enable it on a hosted server.</p>
          </div>
        )}
        {error && <p className="notice border-bad-soft bg-bad-soft text-bad">{error}</p>}
      </div>
    </main>
  );
}

function Header({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
        <Link href="/" className="text-lg font-semibold text-brand">
          PrepMitra
        </Link>
        <div className="flex items-center gap-3">
          <span className="hidden text-sm text-muted sm:inline">{user.name || user.email}</span>
          <button className="btn btn-small" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}

/** Shows the sign-in screen until there is a session, then the app. */
export function SessionGate({ children }: { children: React.ReactNode }) {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const loadedConfig = await api.config();
        if (cancelled) return;
        setConfig(loadedConfig);
        try {
          const me = await api.me();
          if (!cancelled) setUser(me);
        } catch (e) {
          if (!(e instanceof ApiError && e.status === 401)) throw e;
        }
      } catch (e) {
        if (!cancelled) setError(`The server could not be reached. ${errorMessage(e)}`);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) return <p className="p-6 text-sm text-muted">Loading…</p>;
  if (error || !config) {
    return (
      <main className="mx-auto max-w-md p-6">
        <p className="notice border-bad-soft bg-bad-soft text-bad">{error}</p>
      </main>
    );
  }
  if (!user) return <SignIn config={config} onSignedIn={setUser} />;

  return (
    <SessionContext.Provider value={{ user, config, setUser }}>
      <Header user={user} onSignOut={() => api.signOut().then(() => setUser(null))} />
      {config.ai_provider === "fake" && (
        <p className="border-b border-warn-soft bg-warn-soft px-4 py-2 text-center text-sm text-warn">
          Offline placeholder AI is on. The answer key, topic tags and explanations it produces are not real.
          Set AI_PROVIDER=openai for real analysis.
        </p>
      )}
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">{children}</main>
    </SessionContext.Provider>
  );
}
