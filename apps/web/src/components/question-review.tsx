"use client";

import type { Explanation, OptionKey, PracticeQuestion, Question } from "@prepmitra/api-client";
import { useState } from "react";

import { ErrorNotice, QuestionBody } from "@/components/ui";
import { api, errorMessage, OPTION_KEYS } from "@/lib/api";

const OUTCOME_STYLES: Record<string, string> = {
  correct: "bg-good-soft text-good",
  wrong: "bg-bad-soft text-bad",
  skipped: "bg-canvas text-muted",
  ungraded: "bg-warn-soft text-warn",
};
const OUTCOME_LABELS: Record<string, string> = {
  correct: "Correct",
  wrong: "Wrong",
  skipped: "Skipped",
  ungraded: "Not scored",
};

function Practice({ item }: { item: PracticeQuestion }) {
  const [attempt, setAttempt] = useState(item.attempt as null | Record<string, unknown>);
  const [error, setError] = useState<string | null>(null);

  async function choose(option: OptionKey) {
    try {
      const result = await api.attemptPractice(item.id, option);
      setAttempt({ chosen_option: option, ...result });
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <li className="rounded-lg border border-line p-3 text-sm">
      {item.concept && <p className="mb-1 text-xs font-medium text-brand">{item.concept}</p>}
      <p className="whitespace-pre-line">{item.text}</p>
      <ul className="mt-2 flex flex-col gap-1">
        {OPTION_KEYS.map((key) => {
          const isCorrect = attempt && attempt.correct_option === key;
          const isChosen = attempt && attempt.chosen_option === key;
          const tone = isCorrect ? "bg-good-soft" : isChosen ? "bg-bad-soft" : "";
          return (
            <li key={key}>
              <button
                disabled={attempt !== null}
                className={`w-full rounded-md border border-line px-2 py-1 text-left ${tone} ${attempt ? "" : "hover:bg-canvas"}`}
                onClick={() => choose(key)}
              >
                <span className="font-medium">({key})</span> {item.options[key]}
              </button>
            </li>
          );
        })}
      </ul>
      {attempt && (
        <p className="mt-2">
          <span className={`font-medium ${attempt.correct ? "text-good" : "text-bad"}`}>
            {attempt.correct ? "Correct." : `Not quite. The answer is (${String(attempt.correct_option)}).`}
          </span>{" "}
          {String(attempt.explanation ?? "")}
        </p>
      )}
      <ErrorNotice message={error} />
    </li>
  );
}

export function QuestionReview({
  mockId,
  question,
  aiEnabled,
  onChanged,
}: {
  mockId: string;
  question: Question;
  aiEnabled: boolean;
  onChanged: () => void;
}) {
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [practice, setPractice] = useState<PracticeQuestion[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reported, setReported] = useState(false);

  const chosen = question.response?.status === "answered" ? question.response.chosen_option : null;
  const correct = question.key?.correct_option ?? null;
  const outcome = question.outcome ?? "ungraded";
  const keyDoubtful = question.key?.source === "ai" && question.key.confidence < 0.7 && !question.key.user_override;

  async function run<T>(label: string, action: () => Promise<T>, then: (value: T) => void) {
    setBusy(label);
    setError(null);
    try {
      then(await action());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  function highlight(key: string): string {
    if (key === correct) return "bg-good-soft";
    if (key === chosen) return "bg-bad-soft";
    return "";
  }

  async function report() {
    const note = window.prompt("What is wrong with the key or explanation for this question?");
    if (note === null) return;
    run(
      "report",
      () => api.sendFeedback(question.id, explanation ? "wrong_explanation" : "wrong_key", note),
      () => setReported(true),
    );
  }

  return (
    <li className="card flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold">Question {question.number}</span>
        <span className={`pill ${OUTCOME_STYLES[outcome] ?? ""}`}>{OUTCOME_LABELS[outcome] ?? outcome}</span>
        {question.response?.guessed && <span className="pill bg-brand-soft text-brand">Guessed</span>}
        {keyDoubtful && <span className="pill bg-warn-soft text-warn">Check the key</span>}
        {question.subtopic && (
          <span className="text-xs text-muted">
            {question.topic} › {question.subtopic}
          </span>
        )}
        {question.question_type && <span className="text-xs text-muted">· {question.question_type}</span>}
      </div>

      <QuestionBody
        textEn={question.text_en}
        textHi={question.text_hi}
        options={question.options}
        highlight={highlight}
      />

      <p className="text-sm">
        Your answer: <span className="font-medium">{chosen ? `(${chosen})` : "skipped"}</span> · Correct answer:{" "}
        <span className="font-medium">{correct ? `(${correct})` : "not set"}</span>
        {question.key?.user_override && <span className="text-muted"> (set by you)</span>}
      </p>
      {question.key?.source === "ai" && question.key.reason && !explanation && (
        <p className="hint">AI’s reason: {question.key.reason}</p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        {aiEnabled && correct && !explanation && (
          <button
            className="btn btn-small"
            disabled={busy !== null}
            onClick={() => run("explain", () => api.explanation(question.id), setExplanation)}
          >
            {busy === "explain" ? "Writing…" : "Explain"}
          </button>
        )}
        {aiEnabled && correct && !practice && (
          <button
            className="btn btn-small"
            disabled={busy !== null}
            onClick={() => run("practice", () => api.practice(question.id), setPractice)}
          >
            {busy === "practice" ? "Writing…" : "Related practice questions"}
          </button>
        )}
        <label className="flex items-center gap-1 text-xs text-muted">
          Correct option
          <select
            className="field w-auto py-1 text-xs"
            value={correct ?? ""}
            disabled={busy !== null}
            onChange={(event) =>
              run(
                "key",
                () => api.setKey(mockId, question.id, (event.target.value || null) as OptionKey | null),
                () => {
                  setExplanation(null);
                  onChanged();
                },
              )
            }
          >
            <option value="">Not set</option>
            {OPTION_KEYS.map((key) => (
              <option key={key} value={key}>
                ({key})
              </option>
            ))}
          </select>
        </label>
        <button className="btn btn-small" disabled={busy !== null || reported} onClick={report}>
          {reported ? "Reported" : "Report a mistake"}
        </button>
      </div>

      <ErrorNotice message={error} />

      {explanation && (
        <div className="rounded-lg bg-canvas p-3 text-sm">
          <p>{explanation.summary}</p>
          <ul className="mt-2 flex flex-col gap-1">
            {explanation.options.map((option) => (
              <li key={option.key}>
                <span className={`font-medium ${option.is_correct ? "text-good" : "text-bad"}`}>
                  ({option.key}) {option.is_correct ? "Correct." : "Wrong."}
                </span>{" "}
                {option.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      {practice && (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium">Related practice questions</p>
          <p className="hint text-xs">
            Written by AI on the concepts in this question’s other options. They are practice, not predictions
            of the real exam.
          </p>
          <ul className="flex flex-col gap-2">
            {practice.map((item) => (
              <Practice key={item.id} item={item} />
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}
