"use client";

import type { Mock, OptionKey, Question, ResponseIn } from "@prepmitra/api-client";
import { useEffect, useMemo, useState } from "react";

import { ErrorNotice } from "@/components/ui";
import { ANSWER_SOURCE_LABELS, api, errorMessage, OPTION_KEYS } from "@/lib/api";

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

export function AnswerGrid({ mock, onDone }: { mock: Mock; onDone: (mock: Mock) => void }) {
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
      skipped: values.filter((e) => e.status === "skipped").length,
      undetected: values.filter((e) => e.status === "not_detected").length,
      doubtful: values.filter((e) => e.doubtful).length,
    };
  }, [entries]);

  function set(questionId: string, changes: Partial<Entry>) {
    setEntries((current) => ({
      ...current,
      [questionId]: { ...current[questionId], ...changes, doubtful: false },
    }));
  }

  async function confirm() {
    if (!questions) return;
    if (
      counts.undetected > 0 &&
      !window.confirm(`${counts.undetected} questions have no answer. Mark them all as skipped and continue?`)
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
      onDone(await api.confirmResponses(mock.id, counts.undetected > 0));
    } catch (e) {
      setError(errorMessage(e));
      setSaving(false);
    }
  }

  if (!questions) return error ? <ErrorNotice message={error} /> : <p className="hint">Loading your answers…</p>;

  const source = mock.answers_source;
  return (
    <div className="flex flex-col gap-4">
      <div className="card flex flex-col gap-3">
        <h2 className="font-medium">Confirm your answers</h2>
        <p className="text-sm">
          {source === "manual"
            ? "No response sheet or tick marks were found, so enter the option you chose for each question."
            : `Your answers were read from: ${ANSWER_SOURCE_LABELS[source]?.toLowerCase()}. Check them and fix any that are wrong.`}
        </p>
        <p className="text-sm text-muted">
          {counts.answered} answered · {counts.skipped} skipped · {counts.undetected} with no answer yet
          {counts.doubtful > 0 ? ` · ${counts.doubtful} to double-check` : ""}
        </p>
        <p className="hint">
          Tick “Guess” on answers you were unsure of. The report then shows whether guessing gained or lost you
          marks.
        </p>
        <ErrorNotice message={error} />
        <div>
          <button className="btn btn-primary" disabled={saving} onClick={confirm}>
            {saving ? "Saving…" : "Answers are right, analyze"}
          </button>
        </div>
      </div>

      <div className="card overflow-x-auto p-0 sm:p-0">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th className="px-3 py-2 font-medium">Q</th>
              <th className="px-3 py-2 font-medium">Your answer</th>
              <th className="px-3 py-2 font-medium">Guess</th>
            </tr>
          </thead>
          <tbody>
            {questions.map((question) => {
              const entry = entries[question.id];
              const rowTone =
                entry.status === "not_detected" ? "bg-warn-soft" : entry.doubtful ? "bg-brand-soft" : "";
              return (
                <tr key={question.id} className={`border-b border-line last:border-0 ${rowTone}`}>
                  <td className="px-3 py-2 font-medium tabular-nums">
                    {question.number}
                    {entry.status === "not_detected" && (
                      <span className="ml-2 text-xs font-normal text-warn">not detected</span>
                    )}
                    {entry.doubtful && <span className="ml-2 text-xs font-normal text-brand">check</span>}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1">
                      {OPTION_KEYS.map((key) => {
                        const selected = entry.status === "answered" && entry.chosen === key;
                        return (
                          <button
                            key={key}
                            aria-pressed={selected}
                            className={`btn btn-small w-9 px-0 uppercase ${selected ? "btn-primary" : ""}`}
                            onClick={() => set(question.id, { status: "answered", chosen: key })}
                          >
                            {key}
                          </button>
                        );
                      })}
                      <button
                        aria-pressed={entry.status === "skipped"}
                        className={`btn btn-small ${entry.status === "skipped" ? "border-ink bg-ink text-white hover:bg-ink" : ""}`}
                        onClick={() => set(question.id, { status: "skipped", chosen: null, guessed: false })}
                      >
                        Skipped
                      </button>
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label={`Question ${question.number} was a guess`}
                      disabled={entry.status !== "answered"}
                      checked={entry.guessed}
                      onChange={(event) =>
                        setEntries((current) => ({
                          ...current,
                          [question.id]: { ...current[question.id], guessed: event.target.checked },
                        }))
                      }
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
