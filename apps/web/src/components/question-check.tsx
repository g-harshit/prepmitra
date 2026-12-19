"use client";

import type { Mock, Question } from "@prepmitra/api-client";
import { useEffect, useState } from "react";

import { ErrorNotice, QuestionBody } from "@/components/ui";
import { api, errorMessage, OPTION_KEYS } from "@/lib/api";

const LOW_CONFIDENCE = 0.7;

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
    <div className="flex flex-col gap-3">
      <div>
        <label className="label">Question text</label>
        <textarea className="field min-h-28" value={text} onChange={(event) => setText(event.target.value)} />
      </div>
      {OPTION_KEYS.map((key) => (
        <div key={key} className="flex items-center gap-2">
          <span className="w-6 text-sm font-medium">({key})</span>
          <input
            className="field"
            value={options[key]}
            onChange={(event) => setOptions({ ...options, [key]: event.target.value })}
          />
        </div>
      ))}
      <ErrorNotice message={error} />
      <div className="flex gap-2">
        <button className="btn btn-primary btn-small" disabled={saving} onClick={save}>
          Save
        </button>
        <button className="btn btn-small" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </div>
  );
}

export function QuestionCheck({ mock, onDone }: { mock: Mock; onDone: (mock: Mock) => void }) {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [onlyDoubtful, setOnlyDoubtful] = useState(false);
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

  async function confirm() {
    setConfirming(true);
    try {
      onDone(await api.confirmQuestions(mock.id));
    } catch (e) {
      setError(errorMessage(e));
      setConfirming(false);
    }
  }

  if (!questions) return error ? <ErrorNotice message={error} /> : <p className="hint">Loading questions…</p>;

  const doubtful = questions.filter((q) => !q.excluded && q.confidence < LOW_CONFIDENCE);
  const excluded = questions.filter((q) => q.excluded).length;
  const shown = onlyDoubtful ? doubtful : questions;

  return (
    <div className="flex flex-col gap-4">
      <div className="card flex flex-col gap-3">
        <h2 className="font-medium">Check the questions</h2>
        <p className="text-sm">
          {questions.length} questions were read from the paper.
          {doubtful.length > 0
            ? ` ${doubtful.length} look incomplete and are marked below. Fix them or exclude them.`
            : " All of them look complete."}
          {excluded > 0 ? ` ${excluded} excluded.` : ""}
        </p>
        {questions.length !== mock.expected_questions && (
          <p className="notice border-warn-soft bg-warn-soft text-warn">
            {mock.paper_name} normally has {mock.expected_questions} questions. Continue if this mock is
            shorter. If questions are missing, the paper may not have been read fully.
          </p>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <button className="btn btn-primary" disabled={confirming} onClick={confirm}>
            Questions look right, continue
          </button>
          {doubtful.length > 0 && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={onlyDoubtful} onChange={(e) => setOnlyDoubtful(e.target.checked)} />
              Show only the {doubtful.length} to check
            </label>
          )}
        </div>
        <ErrorNotice message={error} />
      </div>

      <ul className="flex flex-col gap-3">
        {shown.map((question) => {
          const low = question.confidence < LOW_CONFIDENCE;
          return (
            <li
              key={question.id}
              className={`card ${question.excluded ? "opacity-60" : ""} ${low && !question.excluded ? "border-warn" : ""}`}
            >
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold">Question {question.number}</span>
                  {low && !question.excluded && <span className="pill bg-warn-soft text-warn">Check this</span>}
                  {question.excluded && <span className="pill bg-canvas text-muted">Excluded</span>}
                  {question.source === "vision" && <span className="pill bg-brand-soft text-brand">Read from scan</span>}
                </div>
                <div className="flex gap-2">
                  {!question.excluded && editing !== question.id && (
                    <button className="btn btn-small" onClick={() => setEditing(question.id)}>
                      Edit
                    </button>
                  )}
                  <button className="btn btn-small" onClick={() => toggleExcluded(question)}>
                    {question.excluded ? "Include" : "Exclude"}
                  </button>
                </div>
              </div>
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
                <QuestionBody textEn={question.text_en} textHi={question.text_hi} options={question.options} />
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
