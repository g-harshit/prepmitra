"use client";

import type { Explanation, OptionKey, PracticeQuestion, Question } from "@prepmitra/api-client";
import { useState } from "react";

import { Bubble, type BubbleState, ErrorNotice, QuestionBody } from "@/components/ui";
import { api, errorMessage, OPTION_KEYS } from "@/lib/api";

const OUTCOME: Record<string, { label: string; tag: string; edge: string }> = {
  correct: { label: "Right", tag: "bg-correct-pale text-correct", edge: "border-l-correct" },
  wrong: { label: "Wrong", tag: "bg-wrong-pale text-wrong", edge: "border-l-wrong" },
  skipped: { label: "Left blank", tag: "bg-desk text-ink-soft", edge: "border-l-rule" },
  ungraded: { label: "Not scored", tag: "bg-unsure-pale text-unsure", edge: "border-l-unsure" },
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

  function state(key: string): BubbleState {
    if (!attempt) return "empty";
    if (attempt.correct_option === key) return "right";
    if (attempt.chosen_option === key) return "wrong";
    return "faint";
  }

  return (
    <li className="flex flex-col gap-2 py-4 first:pt-0 last:pb-0">
      {item.concept && <p className="text-sm font-semibold text-print">{item.concept}</p>}
      <p className="max-w-[68ch] whitespace-pre-line">{item.text}</p>
      <ul className="flex flex-col gap-1">
        {OPTION_KEYS.map((key) => (
          <li key={key}>
            <button
              disabled={attempt !== null}
              className={`flex w-full items-start gap-2.5 rounded-md px-1.5 py-1 text-left ${
                attempt ? "" : "cursor-pointer hover:bg-desk"
              }`}
              onClick={() => choose(key)}
            >
              <Bubble letter={key} size="sm" state={state(key)} />
              <span className="pt-px">{item.options[key]}</span>
            </button>
          </li>
        ))}
      </ul>
      {attempt ? (
        <p className="max-w-[68ch]">
          <span className={`font-semibold ${attempt.correct ? "text-correct" : "text-wrong"}`}>
            {attempt.correct ? "Right." : `The answer is (${String(attempt.correct_option)}).`}
          </span>{" "}
          {String(attempt.explanation ?? "")}
        </p>
      ) : (
        <p className="hint">Tap the option you think is right.</p>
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
  const [fixing, setFixing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reported, setReported] = useState(false);

  const chosen = question.response?.status === "answered" ? question.response.chosen_option : null;
  const correct = question.key?.correct_option ?? null;
  const outcome = OUTCOME[question.outcome ?? "ungraded"] ?? OUTCOME.ungraded;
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

  function bubble(key: string): BubbleState {
    if (key === correct) return "right";
    if (key === chosen) return "wrong";
    return "faint";
  }

  function note(key: string): string | null {
    if (key === chosen && key === correct) return "your answer, and right";
    if (key === chosen) return "your answer";
    if (key === correct) return "right answer";
    return null;
  }

  async function report() {
    const text = window.prompt("What is wrong with the key or the explanation for this question?");
    if (text === null) return;
    run(
      "report",
      () => api.sendFeedback(question.id, explanation ? "wrong_explanation" : "wrong_key", text),
      () => setReported(true),
    );
  }

  return (
    <li
      id={`question-${question.number}`}
      tabIndex={-1}
      className={`sheet flex scroll-mt-4 flex-col gap-4 border-l-4 p-4 sm:p-5 ${outcome.edge}`}
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="numerals text-2xl">{question.number}</span>
        <span className={`tag ${outcome.tag}`}>{outcome.label}</span>
        {question.response?.guessed && <span className="tag bg-ink text-white">guess</span>}
        {keyDoubtful && <span className="tag bg-unsure-pale text-unsure">Check the key</span>}
        {(question.subtopic || question.question_type) && (
          <span className="hint">
            {[question.subtopic, question.question_type].filter(Boolean).join(", ")}
          </span>
        )}
      </div>

      <QuestionBody
        textEn={question.text_en}
        textHi={question.text_hi}
        options={question.options}
        bubble={bubble}
        note={note}
      />

      {!chosen && correct && <p className="hint">You left this blank. The right answer is ({correct}).</p>}
      {!correct && <p className="hint">The key has no answer for this question, so it is not scored.</p>}
      {question.key?.source === "ai" && question.key.reason && !explanation && (
        <p className="hint max-w-[68ch]">Why AI chose ({correct}): {question.key.reason}</p>
      )}

      {explanation && (
        <div className="flex max-w-[68ch] flex-col gap-2 border-t border-rule pt-4">
          <p>{explanation.summary}</p>
          <ul className="flex flex-col gap-1.5">
            {explanation.options.map((option) => (
              <li key={option.key} className="flex items-start gap-2.5">
                <Bubble letter={option.key} size="sm" state={option.is_correct ? "right" : "faint"} />
                <span className="pt-px">{option.reason}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {practice && (
        <div className="flex flex-col gap-3 border-t border-rule pt-4">
          <div>
            <p className="font-semibold">Practice on the other options</p>
            <p className="hint max-w-[62ch]">
              Written by AI about the concepts in this question’s other options. These are for practice and do
              not predict the real exam.
            </p>
          </div>
          <ul className="divide-y divide-rule">
            {practice.map((item) => (
              <Practice key={item.id} item={item} />
            ))}
          </ul>
        </div>
      )}

      {fixing && (
        <div className="flex flex-wrap items-center gap-2 border-t border-rule pt-4">
          <span className="text-sm font-semibold">The right answer is</span>
          {OPTION_KEYS.map((key) => (
            <button
              key={key}
              disabled={busy !== null}
              aria-pressed={correct === key}
              aria-label={`Set the right answer to ${key.toUpperCase()}`}
              className="rounded-full p-0.5"
              onClick={() =>
                run(
                  "key",
                  () => api.setKey(mockId, question.id, key),
                  () => {
                    setExplanation(null);
                    setFixing(false);
                    onChanged();
                  },
                )
              }
            >
              <Bubble letter={key} state={correct === key ? "filled" : "empty"} />
            </button>
          ))}
          <button className="btn btn-small btn-quiet" disabled={busy !== null || reported} onClick={report}>
            {reported ? "Reported, thank you" : "Tell us what is wrong"}
          </button>
          <button className="btn btn-small btn-quiet" onClick={() => setFixing(false)}>
            Cancel
          </button>
        </div>
      )}

      <ErrorNotice message={error} />

      <div className="flex flex-wrap items-center gap-2">
        {aiEnabled && correct && !explanation && (
          <button
            className="btn btn-small"
            disabled={busy !== null}
            onClick={() => run("explain", () => api.explanation(question.id), setExplanation)}
          >
            {busy === "explain" ? "Writing the explanation…" : "Explain this"}
          </button>
        )}
        {aiEnabled && correct && !practice && (
          <button
            className="btn btn-small"
            disabled={busy !== null}
            onClick={() => run("practice", () => api.practice(question.id), setPractice)}
          >
            {busy === "practice" ? "Writing questions…" : "Practice the other options"}
          </button>
        )}
        {!fixing && (
          <button className="btn btn-small btn-quiet" onClick={() => setFixing(true)}>
            {correct ? "Key is wrong?" : "Set the right answer"}
          </button>
        )}
      </div>
    </li>
  );
}
