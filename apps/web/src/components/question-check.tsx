"use client";

import type { Mock, Question } from "@prepmitra/api-client";
import { useEffect, useState } from "react";

import { ActionBar, ErrorNotice, QuestionBody } from "@/components/ui";
import { api, errorMessage, OPTION_KEYS } from "@/lib/api";

const LOW_CONFIDENCE = 0.7;

function firstLine(question: Question): string {
  return (question.text_en ?? question.text_hi ?? "").split("\n")[0] || "No text was read";
}

function Editor({
  mockId,
  question,
  onSaved,
  onCancel,
}: {
  mockId: string;
  question: Question;
  onSaved: (question: Question) => void;
  onCancel: () => void;
}) {
  const language = question.text_en !== null ? "en" : "hi";
  const [text, setText] = useState((language === "en" ? question.text_en : question.text_hi) ?? "");
  const [options, setOptions] = useState<Record<string, string>>(
    Object.fromEntries(OPTION_KEYS.map((key) => [key, question.options[key]?.[language] ?? ""])),
  );
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const merged = Object.fromEntries(
        OPTION_KEYS.map((key) => [key, { ...(question.options[key] ?? {}), [language]: options[key] }]),
      );
      const saved = await api.updateQuestion(mockId, question.id, {
        ...(language === "en" ? { text_en: text } : { text_hi: text }),
        options: merged,
      });
      onSaved(saved);
    } catch (e) {
      setError(errorMessage(e));
      setSaving(false);
    }
  }

  return (
    <div className="flex max-w-[68ch] flex-col gap-3">
      <div>
        <label className="label" htmlFor={`text-${question.id}`}>
          Question text
        </label>
        <textarea
          id={`text-${question.id}`}
          className="field min-h-32"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </div>
      {OPTION_KEYS.map((key) => (
        <div key={key} className="flex items-center gap-2">
          <label htmlFor={`option-${question.id}-${key}`} className="w-7 text-sm font-semibold">
            ({key})
          </label>
          <input
            id={`option-${question.id}-${key}`}
            className="field"
            value={options[key]}
            onChange={(event) => setOptions({ ...options, [key]: event.target.value })}
          />
        </div>
      ))}
      <ErrorNotice message={error} />
      <div className="flex gap-2">
        <button className="btn btn-primary btn-small" disabled={saving} onClick={save}>
          Save question
        </button>
        <button className="btn btn-small btn-quiet" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </div>
  );
}

export function QuestionCheck({ mock, onDone }: { mock: Mock; onDone: (mock: Mock) => void }) {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    api.questions(mock.id).then(setQuestions, (e) => setError(errorMessage(e)));
  }, [mock.id]);

  function replace(updated: Question) {
    setQuestions((current) => current?.map((q) => (q.id === updated.id ? updated : q)) ?? null);
  }

  async function toggleExcluded(question: Question) {
    try {
      replace(await api.updateQuestion(mock.id, question.id, { excluded: !question.excluded }));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  async function readAgain() {
    setConfirming(true);
    try {
      onDone(await api.startMock(mock.id));
    } catch (e) {
      setError(errorMessage(e));
      setConfirming(false);
    }
  }

  async function confirm() {
    setConfirming(true);
    try {
      onDone(await api.confirmQuestions(mock.id));
    } catch (e) {
      setError(errorMessage(e));
      setConfirming(false);
    }
  }

  if (!questions) return error ? <ErrorNotice message={error} /> : <p className="hint">Loading the questions…</p>;

  const doubtful = questions.filter((q) => !q.excluded && q.confidence < LOW_CONFIDENCE);
  const included = questions.filter((q) => !q.excluded).length;
  const complete = included - doubtful.length;

  function row(question: Question) {
    const isOpen = open === question.id || editing === question.id;
    const low = !question.excluded && question.confidence < LOW_CONFIDENCE;
    return (
      <li key={question.id} className={question.excluded ? "bg-desk/60" : ""}>
        <button
          className="flex w-full items-baseline gap-3 px-4 py-3 text-left"
          aria-expanded={isOpen}
          onClick={() => {
            setOpen(isOpen ? null : question.id);
            setEditing(null);
          }}
        >
          <span className="numerals w-8 shrink-0 text-right text-lg">{question.number}</span>
          <span className={`min-w-0 flex-1 truncate ${question.excluded ? "text-ink-soft line-through" : ""}`}>
            {firstLine(question)}
          </span>
          {low && <span className="tag bg-unsure-pale text-unsure">Needs a look</span>}
          {question.excluded && <span className="tag bg-desk text-ink-soft">Left out</span>}
          <span className="hint shrink-0">{isOpen ? "Close" : "Open"}</span>
        </button>
        {isOpen && (
          <div className="flex flex-col gap-4 px-4 pb-5 pl-[3.75rem]">
            {editing === question.id ? (
              <Editor
                mockId={mock.id}
                question={question}
                onSaved={(saved) => {
                  replace(saved);
                  setEditing(null);
                }}
                onCancel={() => setEditing(null)}
              />
            ) : (
              <>
                <QuestionBody textEn={question.text_en} textHi={question.text_hi} options={question.options} />
                <div className="flex flex-wrap gap-2">
                  {!question.excluded && (
                    <button className="btn btn-small" onClick={() => setEditing(question.id)}>
                      Fix the text
                    </button>
                  )}
                  <button className="btn btn-small btn-quiet" onClick={() => toggleExcluded(question)}>
                    {question.excluded ? "Put it back in" : "Leave this question out"}
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </li>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-2">
        <h2 className="display text-2xl">
          {questions.length} questions were read.{" "}
          {doubtful.length === 0 ? "All look complete." : `${doubtful.length} need a look.`}
        </h2>
        <p className="max-w-[62ch] text-ink-soft">
          {doubtful.length === 0
            ? "Open any question to see how it was read. If one is wrong, fix its text or leave it out."
            : "The marked questions seem to be missing text or options. Fix them, or leave them out of the analysis."}
        </p>
        <p className="hint">
          Looks badly wrong?{" "}
          <button
            className="font-semibold text-ink underline underline-offset-4"
            disabled={confirming}
            onClick={readAgain}
          >
            Read the paper again
          </button>
        </p>
        <ErrorNotice message={error} />
      </section>

      {doubtful.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="display text-xl">Needs a look</h3>
          <ul className="sheet divide-y divide-rule border-l-4 border-l-unsure">{doubtful.map(row)}</ul>
        </section>
      )}

      <section className="flex flex-col gap-2">
        {doubtful.length > 0 && <h3 className="display text-xl">Read completely</h3>}
        <ul className="sheet divide-y divide-rule">
          {questions.filter((q) => !doubtful.includes(q)).map(row)}
        </ul>
      </section>

      <ActionBar>
        <p className="hint">
          {complete} complete
          {doubtful.length > 0 ? `, ${doubtful.length} to check` : ""}
          {questions.length - included > 0 ? `, ${questions.length - included} left out` : ""}. Next, your
          answers.
        </p>
        <button className="btn btn-primary" disabled={confirming || included === 0} onClick={confirm}>
          {confirming ? "Saving…" : `Continue with ${included} questions`}
        </button>
      </ActionBar>
    </div>
  );
}
