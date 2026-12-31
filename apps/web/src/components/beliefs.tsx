"use client";

import type { Belief, BeliefCard, BeliefCheckResult, BeliefLedger } from "@prepmitra/api-client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ErrorNotice } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { mockHref } from "@/lib/links";

const POLL_MS = 3000;

/* ---------- the true or false check ---------- */

function Check({ mockId, onClose }: { mockId?: string; onClose: () => void }) {
  const [cards, setCards] = useState<BeliefCard[] | null>(null);
  const [index, setIndex] = useState(0);
  const [result, setResult] = useState<BeliefCheckResult | null>(null);
  const [right, setRight] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.dueBeliefs(mockId).then(setCards, (e) => setError(errorMessage(e)));
  }, [mockId]);

  if (error && !cards) return <ErrorNotice message={error} />;
  if (!cards) return <p className="hint">Loading…</p>;

  if (index >= cards.length) {
    return (
      <div className="sheet flex flex-col gap-3 p-6">
        <p className="display text-2xl">
          {cards.length === 0 ? "Nothing to check right now" : `${right} of ${cards.length} right`}
        </p>
        <p className="max-w-[60ch] text-ink-soft">
          {cards.length === 0
            ? "Statements come back a few days after you answer them."
            : "The ones you got wrong come back tomorrow. The ones you got right come back in three days, and a second right answer clears them."}
        </p>
        <button className="btn btn-primary self-start" onClick={onClose}>
          Back to the list
        </button>
      </div>
    );
  }

  const card = cards[index];

  async function answer(value: boolean) {
    setBusy(true);
    setError(null);
    try {
      const checked = await api.checkBelief(card.id, value);
      setResult(checked);
      if (checked.right) setRight((count) => count + 1);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  function next() {
    setResult(null);
    setIndex((value) => value + 1);
  }

  return (
    <div className="sheet flex flex-col gap-5 p-6" aria-live="polite">
      <div className="flex items-center justify-between gap-3">
        <p className="hint">
          {card.topic ? `${card.topic}: ${card.subtopic}` : "Not sorted into a topic"}
        </p>
        <p className="numerals text-sm text-ink-soft">
          {index + 1} of {cards.length}
        </p>
      </div>
      <p className="max-w-[60ch] text-xl leading-snug">{card.statement}</p>
      <ErrorNotice message={error} />
      {result === null ? (
        <div className="flex flex-wrap gap-3">
          <button className="btn min-w-28" disabled={busy} onClick={() => answer(true)}>
            True
          </button>
          <button className="btn min-w-28" disabled={busy} onClick={() => answer(false)}>
            False
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p
            className={`notice ${
              result.right ? "border-correct bg-correct-pale text-correct" : "border-wrong bg-wrong-pale text-wrong"
            }`}
          >
            <strong className="font-semibold">
              {result.right ? "Right." : "Not right."} It is {result.is_true ? "true" : "false"}.
            </strong>{" "}
            {result.cleared ? "That is twice in a row, so it is cleared." : ""}
          </p>
          <p className="max-w-[60ch]">{result.correction}</p>
          <button className="btn btn-primary self-start" onClick={next}>
            {index + 1 === cards.length ? "Finish" : "Next statement"}
          </button>
        </div>
      )}
    </div>
  );
}

/* ---------- the list ---------- */

function viewText(item: Belief): string {
  if (item.is_true === null) return "Your answer did not show what you think of this. It is waiting in your check.";
  if (item.shown === "believed_true") return "You took this as true. It is false.";
  if (item.shown === "believed_false") return "You took this as false. It is true.";
  return `It is ${item.is_true ? "true" : "false"}.`;
}

function Row({ item, showMock }: { item: Belief; showMock: boolean }) {
  const state = item.cleared
    ? { text: "Cleared", style: "bg-correct-pale text-correct" }
    : item.streak > 0
      ? { text: "Right once", style: "bg-desk text-ink-soft" }
      : item.times_checked > 0
        ? { text: "Got it wrong", style: "bg-wrong-pale text-wrong" }
        : null;
  return (
    <li className="flex flex-col gap-1.5 px-4 py-3.5">
      <p className="max-w-[68ch] font-semibold">{item.statement}</p>
      <p className={`max-w-[68ch] text-sm ${item.shown === "unknown" ? "text-ink-soft" : "text-wrong"}`}>
        {viewText(item)}
      </p>
      {item.correction && <p className="max-w-[68ch] text-ink-soft">{item.correction}</p>}
      <p className="hint flex flex-wrap items-center gap-x-3 gap-y-1">
        {showMock ? (
          <Link href={mockHref(item.mock_id)} className="underline decoration-rule underline-offset-4">
            {item.mock_title || "Mock"}, question {item.question_number}
          </Link>
        ) : (
          <span>Question {item.question_number}</span>
        )}
        {state && <span className={`tag ${state.style}`}>{state.text}</span>}
      </p>
    </li>
  );
}

function List({ items, showMock }: { items: Belief[]; showMock: boolean }) {
  const groups = useMemo(() => {
    const byTopic = new Map<string, Belief[]>();
    for (const item of items) {
      const name = item.topic ? `${item.topic}: ${item.subtopic}` : "Not sorted into a topic";
      byTopic.set(name, [...(byTopic.get(name) ?? []), item]);
    }
    return [...byTopic.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [items]);

  return (
    <div className="flex flex-col gap-5">
      {groups.map(([name, rows]) => (
        <section key={name} className="flex flex-col gap-2">
          <h3 className="flex items-baseline gap-2 font-semibold">
            {name}
            <span className="numerals text-sm text-ink-soft">{rows.length}</span>
          </h3>
          <ul className="sheet divide-y divide-rule">
            {rows.map((item) => (
              <Row key={item.id} item={item} showMock={showMock} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/* ---------- the board: counts, the check, the list ---------- */

const FILTERS = [
  { id: "open", label: "To fix" },
  { id: "cleared", label: "Cleared" },
] as const;

/** For one mock (on its report) or for every mock (the Beliefs page). */
export function BeliefsBoard({ mockId, aiEnabled = true }: { mockId?: string; aiEnabled?: boolean }) {
  const [ledger, setLedger] = useState<BeliefLedger | null>(null);
  const [checking, setChecking] = useState(false);
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["id"]>("open");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.beliefs(mockId).then(setLedger, (e) => setError(errorMessage(e)));
  }, [mockId]);

  useEffect(load, [load]);

  // While the statements are being worked out, ask again every few seconds.
  const building = ledger?.building ?? false;
  useEffect(() => {
    if (!building) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [building, load]);

  if (!ledger) return error ? <ErrorNotice message={error} /> : <p className="hint">Loading…</p>;

  const { counts } = ledger;
  const shown = ledger.items.filter((item) => (filter === "cleared" ? item.cleared : !item.cleared));

  if (building && counts.total === 0) {
    return (
      <div className="sheet flex flex-col gap-3 p-6" role="status">
        <p className="display text-2xl">Reading your wrong answers</p>
        <div className="working-bar max-w-md" />
        <p className="max-w-[62ch] text-ink-soft">
          Each question you got wrong is being broken into the statements it tested, to find the ones you took
          the wrong way. Every statement is then checked a second time. This takes a minute or two.
        </p>
      </div>
    );
  }

  if (mockId && !ledger.built && counts.total === 0) {
    return (
      <div className="sheet flex flex-col gap-4 p-6">
        <p className="display text-2xl">Find what you believe wrongly</p>
        <p className="max-w-[62ch]">
          A wrong answer usually comes from one statement you took the wrong way. This reads every question
          you got wrong, or got right by guessing, and lists those statements, each with the correct fact.
        </p>
        <ErrorNotice message={error} />
        {aiEnabled ? (
          <button
            className="btn btn-primary self-start"
            onClick={() => api.buildBeliefs(mockId).then(setLedger, (e) => setError(errorMessage(e)))}
          >
            Find them in this mock
          </button>
        ) : (
          <p className="hint">This needs AI, which is switched off here.</p>
        )}
      </div>
    );
  }

  if (counts.total === 0) {
    return (
      <p className="max-w-[62ch] text-ink-soft">
        {mockId
          ? "Nothing to fix was found in this mock's wrong answers."
          : "Nothing here yet. The list fills in from the wrong answers in each mock you analyze."}
      </p>
    );
  }

  if (checking) {
    return (
      <Check
        mockId={mockId}
        onClose={() => {
          setChecking(false);
          load();
        }}
      />
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <ErrorNotice message={error} />
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <dl className="flex flex-wrap gap-x-8 gap-y-2">
          {[
            { label: "You took the wrong way", value: counts.wrong },
            { label: "Not checked yet", value: counts.unchecked },
            { label: "Cleared", value: counts.cleared },
          ].map((stat) => (
            <div key={stat.label} className="flex flex-col">
              <dd className="numerals text-3xl">{stat.value}</dd>
              <dt className="hint">{stat.label}</dt>
            </div>
          ))}
        </dl>
        <button className="btn btn-primary" disabled={counts.due === 0} onClick={() => setChecking(true)}>
          {counts.due === 0
            ? "Nothing to check today"
            : `Check ${Math.min(counts.due, 20)} now, true or false`}
        </button>
      </div>
      {building && <p className="hint">Updating this list after a change to an answer or the key…</p>}

      <div role="tablist" aria-label="Which statements" className="flex gap-1.5">
        {FILTERS.map((item) => (
          <button
            key={item.id}
            role="tab"
            aria-selected={filter === item.id}
            className={`btn btn-small ${filter === item.id ? "btn-primary" : ""}`}
            onClick={() => setFilter(item.id)}
          >
            {item.label} {item.id === "cleared" ? counts.cleared : counts.total - counts.cleared}
          </button>
        ))}
      </div>
      {shown.length === 0 ? (
        <p className="text-ink-soft">
          {filter === "cleared" ? "None cleared yet. Two right answers in a row clear one." : "All cleared."}
        </p>
      ) : (
        <List items={shown} showMock={!mockId} />
      )}
      <p className="hint max-w-[68ch]">
        The statements and corrections are written by AI and each was judged a second time on its own before
        it was listed. Check anything that surprises you against your notes.
      </p>
    </div>
  );
}
