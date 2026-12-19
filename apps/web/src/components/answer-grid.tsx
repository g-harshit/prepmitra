"use client";

import type { Mock, OptionKey, Question, ResponseIn } from "@prepmitra/api-client";
import { useEffect, useMemo, useState } from "react";

import { ActionBar, Bubble, ErrorNotice } from "@/components/ui";
import { api, errorMessage, OPTION_KEYS } from "@/lib/api";

const LOW_CONFIDENCE = 0.7;

interface Entry {
  status: "answered" | "skipped" | "not_detected";
  chosen: OptionKey | null;
  guessed: boolean;
  doubtful: boolean;
}

function initialEntry(question: Question): Entry {
  const response = question.response;
  if (!response) return { status: "not_detected", chosen: null, guessed: false, doubtful: false };
  return {
    status: response.status,
    chosen: response.chosen_option ?? null,
    guessed: response.guessed,
    doubtful: response.status === "answered" && response.confidence < LOW_CONFIDENCE,
  };
}

const SOURCE_TEXT: Record<string, string> = {
  response_sheet: "These answers were read from your response sheet.",
  tick_marks: "These answers were read from the marks on your paper.",
  manual: "No response sheet or tick marks were found, so fill in the bubble you chose for each question.",
};

/** The answer step, laid out like the OMR sheet the user filled in the exam hall. */
export function AnswerSheet({ mock, onDone }: { mock: Mock; onDone: (mock: Mock) => void }) {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [entries, setEntries] = useState<Record<string, Entry>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.questions(mock.id).then(
      (loaded) => {
        const active = loaded.filter((q) => !q.excluded);
        setQuestions(active);
        setEntries(Object.fromEntries(active.map((q) => [q.id, initialEntry(q)])));
      },
      (e) => setError(errorMessage(e)),
    );
  }, [mock.id]);

  const counts = useMemo(() => {
    const values = Object.values(entries);
    return {
      answered: values.filter((e) => e.status === "answered").length,
      blank: values.filter((e) => e.status === "skipped").length,
      unread: values.filter((e) => e.status === "not_detected").length,
      doubtful: values.filter((e) => e.doubtful).length,
    };
  }, [entries]);

  function update(questionId: string, change: (entry: Entry) => Entry) {
    setEntries((current) => ({ ...current, [questionId]: change(current[questionId]) }));
  }

  function press(questionId: string, key: OptionKey) {
    update(questionId, (entry) =>
      entry.status === "answered" && entry.chosen === key
        ? { status: "skipped", chosen: null, guessed: false, doubtful: false }
        : { status: "answered", chosen: key, guessed: entry.guessed, doubtful: false },
    );
  }

  function blankUnread() {
    setEntries((current) =>
      Object.fromEntries(
        Object.entries(current).map(([id, entry]) => [
          id,
          entry.status === "not_detected" ? { ...entry, status: "skipped" as const } : entry,
        ]),
      ),
    );
  }

  async function readAgain() {
    if (!window.confirm("Read your marks from the paper again? This replaces what is on this sheet.")) return;
    setSaving(true);
    try {
      onDone(await api.rereadResponses(mock.id));
    } catch (e) {
      setError(errorMessage(e));
      setSaving(false);
    }
  }

  async function confirm() {
    if (!questions) return;
    if (
      counts.unread > 0 &&
      !window.confirm(`${counts.unread} questions have no answer. Treat them as left blank and continue?`)
    ) {
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload: ResponseIn[] = questions.map((question) => {
        const entry = entries[question.id];
        return {
          question_id: question.id,
          status: entry.status,
          chosen_option: entry.status === "answered" ? entry.chosen : null,
          guessed: entry.guessed,
        };
      });
      await api.saveResponses(mock.id, payload);
      onDone(await api.confirmResponses(mock.id, counts.unread > 0));
    } catch (e) {
      setError(errorMessage(e));
      setSaving(false);
    }
  }

  if (!questions) return error ? <ErrorNotice message={error} /> : <p className="hint">Loading your answers…</p>;

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-col gap-2">
        <h2 className="display text-2xl">
          {mock.answers_source === "manual" ? "Fill in your answers" : "Check your answers"}
        </h2>
        <p className="max-w-[62ch] text-ink-soft">
          {SOURCE_TEXT[mock.answers_source] ?? SOURCE_TEXT.manual} Tap a bubble to fill it. Tap it again to
          leave the question blank.
        </p>
        <ul className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-ink-soft">
          <li className="flex items-center gap-1.5">
            <Bubble letter="b" size="sm" state="filled" /> your answer
          </li>
          <li className="flex items-center gap-1.5">
            <span className="inline-block h-6 w-10 rounded-sm bg-unsure-pale" /> not read, needs your answer
          </li>
          <li className="flex items-center gap-1.5">
            <span className="tag bg-ink text-white">guess</span> you were unsure
          </li>
        </ul>
        <p className="hint">
          Marked your answers on the paper?{" "}
          <button
            className="font-semibold text-ink underline underline-offset-4"
            disabled={saving}
            onClick={readAgain}
          >
            Read the marks again
          </button>
          . Coloured pen marks on the option letters are read. Black ink cannot be told from print.
        </p>
        <ErrorNotice message={error} />
      </section>

      <section className="sheet border-t-4 border-t-print px-3 py-4 sm:px-5">
        <ol className="columns-1 gap-x-8 sm:columns-2 lg:columns-3">
          {questions.map((question) => {
            const entry = entries[question.id];
            const unread = entry.status === "not_detected";
            return (
              <li
                key={question.id}
                className={`flex break-inside-avoid items-center gap-1.5 rounded-sm px-1.5 py-1 ${
                  unread ? "bg-unsure-pale" : entry.doubtful ? "bg-print-pale" : ""
                }`}
              >
                <span className="numerals w-8 shrink-0 text-right text-base">{question.number}</span>
                {OPTION_KEYS.map((key) => {
                  const filled = entry.status === "answered" && entry.chosen === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      aria-pressed={filled}
                      aria-label={`Question ${question.number}, option ${key.toUpperCase()}`}
                      className="rounded-full p-0.5"
                      onClick={() => press(question.id, key)}
                    >
                      <Bubble letter={key} state={filled ? "filled" : "empty"} />
                    </button>
                  );
                })}
                {entry.status === "answered" ? (
                  <button
                    type="button"
                    aria-pressed={entry.guessed}
                    aria-label={`Question ${question.number} was a guess`}
                    className={`tag ml-1 cursor-pointer border ${
                      entry.guessed ? "border-ink bg-ink text-white" : "border-rule bg-sheet text-ink-soft"
                    }`}
                    onClick={() => update(question.id, (e) => ({ ...e, guessed: !e.guessed }))}
                  >
                    guess
                  </button>
                ) : (
                  <span className="ml-1 text-sm text-ink-soft">
                    {unread ? "not read" : "blank"}
                  </span>
                )}
                {entry.doubtful && <span className="text-sm font-semibold text-print">check</span>}
              </li>
            );
          })}
        </ol>
      </section>

      <ActionBar>
        <p className="hint">
          {counts.answered} answered, {counts.blank} blank
          {counts.unread > 0 && (
            <>
              , <span className="font-semibold text-unsure">{counts.unread} not read</span>{" "}
              <button className="font-semibold text-ink underline underline-offset-4" onClick={blankUnread}>
                Leave them blank
              </button>
            </>
          )}
          {counts.doubtful > 0 ? `, ${counts.doubtful} to double-check` : ""}
        </p>
        <button className="btn btn-primary" disabled={saving} onClick={confirm}>
          {saving ? "Saving…" : "Score my answers"}
        </button>
      </ActionBar>
    </div>
  );
}
