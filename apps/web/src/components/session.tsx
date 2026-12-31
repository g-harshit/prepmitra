"use client";

import type { PublicConfig, User } from "@prepmitra/api-client";
import { ApiError } from "@prepmitra/api-client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import Script from "next/script";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

import { Landing } from "@/components/landing";
import { ErrorNotice, Wordmark } from "@/components/ui";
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
    google.accounts.id.renderButton(holder.current, {
      theme: "outline",
      size: "large",
      shape: "pill",
      text: "continue_with",
    });
  }, [ready, clientId, onCredential]);

  return (
    <>
      <Script src="https://accounts.google.com/gsi/client" onReady={() => setReady(true)} />
      <div ref={holder} />
    </>
  );
}

/** The sign-in buttons, placed inside the landing page. */
function SignInControls({
  config,
  problem,
  onSignedIn,
}: {
  config: PublicConfig | null;
  problem: string | null;
  onSignedIn: (user: User) => void;
}) {
  const [error, setError] = useState<string | null>(null);

  const withGoogle = useCallback(
    (credential: string) => {
      api.signInWithGoogle(credential).then(onSignedIn, (e) => setError(errorMessage(e)));
    },
    [onSignedIn],
  );

  if (problem) return <ErrorNotice message={problem} />;
  // The page itself does not wait for the server. Only these buttons do.
  if (!config) return <p className="hint">Getting sign-in ready…</p>;
  return (
    <>
      {config.google_client_id && <GoogleButton clientId={config.google_client_id} onCredential={withGoogle} />}
      {config.dev_login && (
        <>
          <button
            className={`btn ${config.google_client_id ? "" : "btn-primary"}`}
            onClick={() => api.signInForDevelopment().then(onSignedIn, (e) => setError(errorMessage(e)))}
          >
            Continue as local developer
          </button>
          <p className="hint max-w-[46ch]">
            This sign-in needs no password. It appears because AUTH_DEV_LOGIN is on, which is for your own
            computer only.
          </p>
        </>
      )}
      {!config.google_client_id && !config.dev_login && (
        <p className="hint">Sign-in is not set up on this server yet.</p>
      )}
      <ErrorNotice message={error} />
      <p className="hint max-w-[46ch]">
        Free while it is being tested. By signing in you agree to the{" "}
        <Link href="/terms" className="underline underline-offset-4">
          terms
        </Link>{" "}
        and the{" "}
        <Link href="/privacy" className="underline underline-offset-4">
          privacy policy
        </Link>
        .
      </p>
    </>
  );
}

/*
 * Whether this browser has signed in before, kept so that a returning user is not
 * shown the landing page while their session is being checked. layout.tsx reads the
 * same key before the page is drawn and marks the document with the class below.
 */
const SIGNED_IN_KEY = "pm_signed_in";

function rememberSignedIn(signedIn: boolean): void {
  try {
    if (signedIn) localStorage.setItem(SIGNED_IN_KEY, "1");
    else localStorage.removeItem(SIGNED_IN_KEY);
  } catch {
    // Storage can be unavailable. The only cost is a glimpse of the landing page.
  }
  document.documentElement.classList.toggle("returning", signedIn);
}

function Header({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  return (
    <header className="border-b border-rule bg-sheet">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
        <Link href="/" aria-label="PrepMitra, your mocks">
          <Wordmark />
        </Link>
        <div className="flex items-center gap-1">
          <Link href="/beliefs" className="btn btn-small btn-quiet">
            Beliefs
          </Link>
          <Link href="/practice" className="btn btn-small btn-quiet">
            Practice
          </Link>
          <span className="hidden text-sm text-ink-soft sm:inline">{user.name || user.email}</span>
          <button className="btn btn-small btn-quiet" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}

/** Shows the sign-in screen until there is a session, then the app. */
const PUBLIC_PAGES = /^\/(privacy|terms)\/?$/;

export function SessionGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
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
          if (cancelled) return;
          rememberSignedIn(true);
          setUser(me);
        } catch (e) {
          if (!(e instanceof ApiError && e.status === 401)) throw e;
          rememberSignedIn(false);
        }
      } catch (e) {
        if (cancelled) return;
        // Show the page with the error in it, but keep the memory of the sign-in.
        document.documentElement.classList.remove("returning");
        setError(`The server could not be reached. ${errorMessage(e)}`);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  const signedIn = useCallback((me: User) => {
    rememberSignedIn(true);
    setUser(me);
  }, []);

  // The privacy policy and terms are for anyone, signed in or not.
  if (PUBLIC_PAGES.test(pathname)) return <>{children}</>;

  if (!user) {
    // A visitor sees the page at once, even while the server is waking: only the
    // sign-in buttons wait for it. A returning user sees "Loading" instead.
    return (
      <>
        {loading && <p className="hint returning-only p-6">Loading…</p>}
        <div className={loading ? "visitor-only" : ""}>
          <Landing signIn={<SignInControls config={config} problem={error} onSignedIn={signedIn} />} />
        </div>
      </>
    );
  }
  if (!config) return null;

  return (
    <SessionContext.Provider value={{ user, config, setUser }}>
      <Header user={user} onSignOut={() =>
          api.signOut().then(() => {
            rememberSignedIn(false);
            setUser(null);
          })
        } />
      {config.ai_note && (
        <p className="border-b border-wrong/30 bg-wrong-pale px-4 py-2 text-center text-sm text-wrong">
          {config.ai_note}
        </p>
      )}
      {config.ai_provider === "fake" && (
        <p className="border-b border-unsure/30 bg-unsure-pale px-4 py-2 text-center text-sm text-unsure">
          Placeholder AI is on, so the answer key, topic tags and explanations are not real. Set
          AI_PROVIDER=openai for real analysis.
        </p>
      )}
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-7">{children}</main>
    </SessionContext.Provider>
  );
}
