"use client";

import type { PublicConfig, User } from "@prepmitra/api-client";
import { ApiError } from "@prepmitra/api-client";
import Link from "next/link";
import Script from "next/script";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

import { Bubble, type BubbleState, ErrorNotice, Wordmark } from "@/components/ui";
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

/* A marked answer sheet, drawn as an example of what the report reads from. */
const EXAMPLE_ROWS: { number: number; chosen: string | null; correct: string }[] = [
  { number: 41, chosen: "b", correct: "b" },
  { number: 42, chosen: "a", correct: "c" },
  { number: 43, chosen: "d", correct: "d" },
  { number: 44, chosen: null, correct: "a" },
  { number: 45, chosen: "c", correct: "b" },
  { number: 46, chosen: "a", correct: "a" },
  { number: 47, chosen: "d", correct: "d" },
  { number: 48, chosen: "b", correct: "c" },
];

function ExampleSheet() {
  function state(row: (typeof EXAMPLE_ROWS)[number], key: string): BubbleState {
    if (row.chosen === key) return key === row.correct ? "right" : "wrong";
    if (row.correct === key && row.chosen !== null) return "faint";
    return "empty";
  }
  return (
    <figure className="sheet w-full max-w-sm p-5">
      <figcaption className="mb-4 flex items-baseline justify-between border-b border-print-line pb-3">
        <span className="font-semibold">An example, after marking</span>
        <span className="hint">Questions 41 to 48</span>
      </figcaption>
      <ul className="grid grid-cols-2 gap-x-6 gap-y-2">
        {EXAMPLE_ROWS.map((row) => (
          <li key={row.number} className="flex items-center gap-1.5">
            <span className="numerals w-6 text-right text-sm text-ink-soft">{row.number}</span>
            {["a", "b", "c", "d"].map((key) => (
              <Bubble key={key} letter={key} size="sm" state={state(row, key)} />
            ))}
          </li>
        ))}
      </ul>
      <dl className="mt-5 flex flex-col gap-2 border-t border-print-line pt-4 text-sm">
        <div className="flex justify-between gap-4">
          <dt>Polity, statement-based questions</dt>
          <dd className="numerals text-wrong">−2.00</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt>Environment, match the following</dt>
          <dd className="numerals text-wrong">−0.67</dd>
        </div>
        <div className="flex justify-between gap-4">
          <dt>Modern history</dt>
          <dd className="numerals text-correct">4 of 4</dd>
        </div>
      </dl>
    </figure>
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
    <main className="mx-auto grid min-h-dvh w-full max-w-5xl items-center gap-10 px-5 py-10 md:grid-cols-[1.1fr_0.9fr]">
      <div className="flex flex-col gap-6">
        <Wordmark />
        <h1 className="display text-[2.6rem] sm:text-[3.4rem]">See where your mock marks went.</h1>
        <p className="max-w-[46ch] text-lg text-ink-soft">
          Upload a mock paper as a PDF. PrepMitra reads your answers, scores them with negative marking, and
          shows which topics and question types cost you the most.
        </p>
        <div className="flex flex-col items-start gap-3">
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
        </div>
        <p className="hint">You choose your exam after signing in. More exams are being added.</p>
      </div>
      <div className="flex justify-center md:justify-end">
        <ExampleSheet />
      </div>
    </main>
  );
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

  if (loading) return <p className="hint p-6">Loading…</p>;
  if (error || !config) {
    return (
      <main className="mx-auto max-w-md p-6">
        <ErrorNotice message={error} />
      </main>
    );
  }
  if (!user) return <SignIn config={config} onSignedIn={setUser} />;

  return (
    <SessionContext.Provider value={{ user, config, setUser }}>
      <Header user={user} onSignOut={() => api.signOut().then(() => setUser(null))} />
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
