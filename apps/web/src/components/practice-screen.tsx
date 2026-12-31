"use client";

import type { OptionKey, PracticeItem, PracticeSet } from "@prepmitra/api-client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ActionBar, Bubble, type BubbleState, ErrorNotice, MarksBar, Notes } from "@/components/ui";
import { api, errorMessage, OPTION_KEYS } from "@/lib/api";
import { mockHref } from "@/lib/links";

const POLL_MS = 3000;

const LEVEL_LABELS: Record<string, string> = { easy: "easier level", medium: "medium level", hard: "harder level" };

function Plan({ set }: { set: PracticeSet }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {set.plan.map((row) => (
        <li key={row.subtopic_slug} className="tag border border-rule bg-sheet font-medium">
          {row.subtopic}
          <span className="text-ink-soft">
            {row.count} questions, {LEVEL_LABELS[row.level] ?? row.level}
          </span>
        </li>
      ))}
    </ul>
  );
}

/* ---------- one question ---------- */

function bubbleFor(item: PracticeItem, key: string, finished: boolean): BubbleState {
  if (!finished) return item.chosen_option === key ? "filled" : "empty";
  if (key === item.correct_option) return "right";
  return item.chosen_option === key ? "wrong" : "faint";
}

function Report({ setId, item }: { setId: string; item: PracticeItem }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [sent, setSent] = useState(item.reported);
  const [error, setError] = useState<string | null>(null);

  if (sent) return <p className="hint">Reported. This question will not be used in new tests.</p>;
  if (!open) {
    return (
      <button className="btn btn-small btn-quiet self-start" onClick={() => setOpen(true)}>
        Report a problem with this question
      </button>
    );
  }
  return (
    <form
      className="flex max-w-xl flex-col gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        api.reportPracticeItem(setId, item.id, note).then(
          () => setSent(true),
          (e) => setError(errorMessage(e)),
        );
      }}
    >
      <label className="label" htmlFor={`report-${item.id}`}>
        What is wrong with it?
      </label>
      <textarea
        id={`report-${item.id}`}
        className="field"
        rows={2}
        maxLength={2000}
        placeholder="For example: two options are correct, or the answer is out of date."
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      <ErrorNotice message={error} />
      <div className="flex gap-2">
        <button className="btn btn-small btn-primary" type="submit">
          Send report
        </button>
        <button className="btn btn-small" type="button" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function QuestionCard({
  setId,
  item,
  finished,
  onChoose,
}: {
  setId: string;
  item: PracticeItem;
  finished: boolean;
  onChoose: (item: PracticeItem, option: OptionKey | null) => void;
}) {
  const verdict = !finished
    ? null
    : item.chosen_option === null
      ? { text: "Left blank", style: "bg-desk text-ink-soft" }
      : item.chosen_option === item.correct_option
        ? { text: "Right", style: "bg-correct-pale text-correct" }
        : { text: "Wrong", style: "bg-wrong-pale text-wrong" };
  const reasons = new Map((item.explanation?.options ?? []).map((option) => [option.key, option.reason]));

  return (
    <li className="sheet flex flex-col gap-4 p-5" id={`practice-${item.position}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="numerals text-lg">{item.position}</span>
        <span className="hint">
          {item.topic}: {item.subtopic}
        </span>
        {verdict && <span className={`tag ${verdict.style}`}>{verdict.text}</span>}
      </div>
      <p className="max-w-[68ch] whitespace-pre-line">{item.text}</p>
      <ul className="flex max-w-[68ch] flex-col gap-1.5" role={finished ? undefined : "radiogroup"}>
        {OPTION_KEYS.map((key) => {
          const text = item.options[key];
          if (!text) return null;
          const state = bubbleFor(item, key, finished);
          const body = (
            <>
              <Bubble letter={key} size="sm" state={state} />
              <span className="pt-px text-left">
                {text}
                {finished && key === item.correct_option && (
                  <span className="ml-2 text-sm font-semibold text-correct">Correct answer</span>
                )}
                {finished && key === item.chosen_option && key !== item.correct_option && (
                  <span className="ml-2 text-sm font-semibold text-wrong">Your answer</span>
                )}
                {finished && reasons.get(key) && (
                  <span className="mt-0.5 block text-sm text-ink-soft">{reasons.get(key)}</span>
                )}
              </span>
            </>
          );
          return (
            <li key={key}>
              {finished ? (
                <div className="flex items-start gap-2.5 px-2 py-1.5">{body}</div>
              ) : (
                <button
                  role="radio"
                  aria-checked={item.chosen_option === key}
                  className={`flex w-full cursor-pointer items-start gap-2.5 rounded-md px-2 py-1.5 hover:bg-desk ${
                    item.chosen_option === key ? "bg-desk" : ""
                  }`}
                  onClick={() => onChoose(item, item.chosen_option === key ? null : key)}
                >
                  {body}
                </button>
              )}
            </li>
          );
        })}
      </ul>
      {finished && item.explanation?.summary && (
        <p className="max-w-[68ch] border-l-4 border-rule pl-3 text-ink-soft">{item.explanation.summary}</p>
      )}
      {finished && <Report setId={setId} item={item} />}
    </li>
  );
}

/* ---------- the result ---------- */

function Result({ set }: { set: PracticeSet }) {
  const correct = set.correct ?? 0;
  const wrong = set.wrong ?? 0;
  const skipped = set.skipped ?? 0;
  const bySubtopic = useMemo(() => {
    const rows = new Map<string, { right: number; total: number }>();
    for (const item of set.items) {
      const row = rows.get(item.subtopic) ?? { right: 0, total: 0 };
      row.total += 1;
      if (item.chosen_option && item.chosen_option === item.correct_option) row.right += 1;
      rows.set(item.subtopic, row);
    }
    return [...rows.entries()];
  }, [set.items]);

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-x-8 gap-y-2">
        <p className="score text-[4.5rem] sm:text-[5.5rem]">
          {correct}
          <span className="display ml-3 text-3xl text-ink-soft">of {set.questions} right</span>
        </p>
        <p className="max-w-[36ch] pb-3 text-ink-soft">
          {wrong} wrong and {skipped} left blank. With {set.exam_name} marking that is {set.score} of{" "}
          {set.max_score}.
        </p>
      </div>
      <MarksBar counts={{ correct, wrong, skipped }} height="h-4" />
      <ul className="flex flex-wrap gap-x-8 gap-y-1 text-sm">
        {bySubtopic.map(([name, row]) => (
          <li key={name} className="flex items-baseline gap-2">
            <span className="text-ink-soft">{name}</span>
            <span className="numerals text-base">
              {row.right} of {row.total}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/* ---------- the screen ---------- */

export function PracticeScreen() {
  const id = useSearchParams().get("id") ?? "";
  const router = useRouter();
  const [set, setSet] = useState<PracticeSet | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [finishing, setFinishing] = useState(false);

  const load = useCallback(() => {
    api.practiceSet(id).then(setSet, (e) => setError(errorMessage(e)));
  }, [id]);

  useEffect(load, [load]);

  // While the questions are being written, ask again every few seconds.
  const waiting = set?.status === "preparing" || set?.status === "writing";
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, load]);

  function choose(item: PracticeItem, option: OptionKey | null) {
    if (!set) return;
    // Show the choice at once, then save it. A failed save puts the old one back.
    const before = set;
    setSet({
      ...set,
      items: set.items.map((other) => (other.id === item.id ? { ...other, chosen_option: option } : other)),
    });
    setError(null);
    api.savePracticeAnswer(set.id, item.id, option).catch((e) => {
      setSet(before);
      setError(errorMessage(e));
    });
  }

  async function finish() {
    if (!set) return;
    setFinishing(true);
    try {
      setSet(await api.finishPracticeSet(set.id));
      window.scrollTo({ top: 0 });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setFinishing(false);
    }
  }

  async function remove() {
    if (!set) return;
    try {
      await api.deletePracticeSet(set.id);
      router.push(set.mock_id ? mockHref(set.mock_id) : "/practice");
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  if (!set) {
    return error ? <ErrorNotice message={error} /> : <p className="hint">Loading the practice test…</p>;
  }

  const finished = set.status === "finished";
  const answered = set.items.filter((item) => item.chosen_option).length;
  const back = set.mock_id ? { href: mockHref(set.mock_id), label: "Back to the mock" } : { href: "/practice", label: "All practice tests" };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Link href={back.href} className="hint self-start underline decoration-rule underline-offset-4">
          {back.label}
        </Link>
        <h1 className="display text-3xl sm:text-4xl">Practice: {set.title}</h1>
        <p className="hint">
          {set.exam_name}, {set.paper_name}
        </p>
        <Plan set={set} />
      </div>

      <ErrorNotice message={error} />
      <Notes notes={set.notes} />

      {waiting && (
        <div className="sheet flex flex-col gap-3 p-6" role="status">
          <p className="display text-2xl">Writing your practice test</p>
          <div className="working-bar max-w-md" />
          <p className="text-ink-soft">
            There are not enough questions on these topics yet, so new ones are being written and each is being
            solved a second time as a check. This usually takes a minute or two.
          </p>
          <p className="hint">You can leave this page. The test waits under Practice.</p>
        </div>
      )}

      {set.status === "failed" && (
        <div className="sheet flex flex-col gap-3 border-l-4 border-l-wrong p-6">
          <p className="display text-2xl">This practice test could not be prepared</p>
          <p>{set.failure_reason}</p>
          <div className="flex flex-wrap gap-3">
            <Link href={back.href} className="btn btn-primary">
              {back.label}
            </Link>
            <button className="btn" onClick={remove}>
              Delete this test
            </button>
          </div>
        </div>
      )}

      {finished && <Result set={set} />}

      {(set.status === "ready" || finished) && (
        <>
          <p className="hint max-w-[68ch]">
            These questions are written by AI and each was solved a second time before it was used. They are
            practice, not predictions of the exam. {finished ? "If one looks wrong, report it." : ""}
          </p>
          <ol className="flex flex-col gap-4">
            {set.items.map((item) => (
              <QuestionCard key={item.id} setId={set.id} item={item} finished={finished} onChoose={choose} />
            ))}
          </ol>
        </>
      )}

      {set.status === "ready" && (
        <ActionBar>
          <p className="text-sm text-ink-soft">
            <span className="numerals text-base text-ink">{answered}</span> of {set.items.length} answered. Wrong
            answers lose marks, as in the exam.
          </p>
          <button className="btn btn-primary" disabled={finishing} onClick={finish}>
            {finishing ? "Checking…" : "Finish and see the answers"}
          </button>
        </ActionBar>
      )}

      {finished && (
        <div className="flex flex-wrap gap-3">
          <Link href={back.href} className="btn btn-primary">
            {back.label}
          </Link>
          <Link href="/practice" className="btn">
            All practice tests
          </Link>
        </div>
      )}
    </div>
  );
}
