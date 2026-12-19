"use client";

import type { ExplanationLanguage, GroupRow, Mock, Question, Report } from "@prepmitra/api-client";
import { useCallback, useEffect, useMemo, useState } from "react";

import { QuestionReview } from "@/components/question-review";
import { useSession } from "@/components/session";
import { ErrorNotice, Notes } from "@/components/ui";
import { ANSWER_SOURCE_LABELS, api, errorMessage, KEY_SOURCE_LABELS, percent } from "@/lib/api";

function Stat({ label, value, tone }: { label: string; value: string | number; tone?: string }) {
  return (
    <div className="rounded-lg border border-line px-3 py-2">
      <p className="text-xs text-muted">{label}</p>
      <p className={`text-lg font-semibold tabular-nums ${tone ?? ""}`}>{value}</p>
    </div>
  );
}

function Breakdown({ title, rows, firstColumn }: { title: string; rows: GroupRow[]; firstColumn: string }) {
  if (rows.length === 0) return null;
  return (
    <section className="card">
      <h3 className="font-medium">{title}</h3>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[30rem] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th className="py-2 pr-3 font-medium">{firstColumn}</th>
              <th className="px-2 py-2 text-right font-medium">Questions</th>
              <th className="px-2 py-2 text-right font-medium">Correct</th>
              <th className="px-2 py-2 text-right font-medium">Wrong</th>
              <th className="px-2 py-2 text-right font-medium">Skipped</th>
              <th className="px-2 py-2 text-right font-medium">Accuracy</th>
              <th className="py-2 pl-2 text-right font-medium">Marks lost</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.name} className="border-b border-line last:border-0">
                <td className="py-2 pr-3">
                  {row.name}
                  {row.small_sample && <span className="ml-2 text-xs text-muted">few questions</span>}
                </td>
                <td className="px-2 py-2 text-right tabular-nums">{row.total}</td>
                <td className="px-2 py-2 text-right tabular-nums text-good">{row.correct}</td>
                <td className="px-2 py-2 text-right tabular-nums text-bad">{row.wrong}</td>
                <td className="px-2 py-2 text-right tabular-nums">{row.skipped}</td>
                <td className="px-2 py-2 text-right tabular-nums">{percent(row.accuracy)}</td>
                <td className="py-2 pl-2 text-right font-medium tabular-nums">{row.marks_lost}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const FILTERS = [
  { id: "all", label: "All" },
  { id: "wrong", label: "Wrong" },
  { id: "guessed", label: "Guessed" },
  { id: "skipped", label: "Skipped" },
  { id: "correct", label: "Correct" },
] as const;
type FilterId = (typeof FILTERS)[number]["id"];

export function ReportView({ mock, onMockChange }: { mock: Mock; onMockChange: () => void }) {
  const { user, setUser, config } = useSession();
  const [report, setReport] = useState<Report | null>(null);
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [filter, setFilter] = useState<FilterId>("wrong");
  const [topic, setTopic] = useState("");
  const [questionType, setQuestionType] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api.report(mock.id), api.questions(mock.id)]).then(
      ([loadedReport, loadedQuestions]) => {
        setReport(loadedReport);
        setQuestions(loadedQuestions);
      },
      (e) => setError(errorMessage(e)),
    );
  }, [mock.id]);

  useEffect(load, [load]);

  const onQuestionChanged = useCallback(() => {
    load();
    onMockChange();
  }, [load, onMockChange]);

  const shown = useMemo(() => {
    return (questions ?? []).filter((q) => {
      if (q.excluded) return false;
      if (filter === "guessed" && !q.response?.guessed) return false;
      if (filter !== "all" && filter !== "guessed" && q.outcome !== filter) return false;
      if (topic && q.topic !== topic) return false;
      if (questionType && q.question_type !== questionType) return false;
      return true;
    });
  }, [questions, filter, topic, questionType]);

  async function changeLanguage(language: ExplanationLanguage) {
    try {
      setUser(await api.setExplanationLanguage(language));
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  if (!report || !questions) {
    return error ? <ErrorNotice message={error} /> : <p className="hint">Loading the report…</p>;
  }

  const summary = report.summary;
  const topics = report.by_topic.map((row) => row.name).filter((name) => name !== "Untagged");
  const types = report.by_question_type.map((row) => row.name).filter((name) => name !== "Untagged");

  return (
    <div className="flex flex-col gap-5">
      <ErrorNotice message={error} />
      <section className="card flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm text-muted">Score</p>
            <p className="text-3xl font-semibold tabular-nums">
              {summary.score} <span className="text-lg font-normal text-muted">/ {summary.max_score}</span>
            </p>
          </div>
          <p className="hint">
            {report.marking.marks_per_question} marks per question, {report.marking.penalty_per_wrong} deducted
            for a wrong answer
          </p>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
          <Stat label="Correct" value={summary.correct} tone="text-good" />
          <Stat label="Wrong" value={summary.wrong} tone="text-bad" />
          <Stat label="Skipped" value={summary.skipped} />
          <Stat label="Accuracy on attempted" value={percent(summary.accuracy)} />
          <Stat label="Marks lost to wrong answers" value={summary.marks_lost} tone="text-bad" />
        </div>
        <p className="hint">
          Answer key: {KEY_SOURCE_LABELS[report.key_source] ?? report.key_source}. Your answers:{" "}
          {ANSWER_SOURCE_LABELS[report.answers_source] ?? report.answers_source}.
          {report.excluded > 0 ? ` ${report.excluded} questions excluded.` : ""}
        </p>
        {summary.ungraded > 0 && (
          <p className="notice border-warn-soft bg-warn-soft text-warn">
            {summary.ungraded} questions have no answer in the key and are not scored. Set the correct option
            for each one in the question review below.
          </p>
        )}
        {report.flagged_key_answers > 0 && (
          <p className="notice border-warn-soft bg-warn-soft text-warn">
            The AI was unsure about {report.flagged_key_answers} answers in the key. They are marked “Check the
            key” below. Change any that are wrong and the score updates.
          </p>
        )}
        <Notes notes={report.notes} />
      </section>

      {report.tagged && (report.weakest.length > 0 || report.strongest.length > 0) && (
        <section className="grid gap-3 sm:grid-cols-2">
          <div className="card">
            <h3 className="font-medium">Cost you the most marks</h3>
            {report.weakest.length === 0 ? (
              <p className="hint mt-2">No area lost marks.</p>
            ) : (
              <ul className="mt-2 flex flex-col gap-2 text-sm">
                {report.weakest.map((row) => (
                  <li key={row.name} className="flex justify-between gap-3">
                    <span>
                      {row.name}
                      {row.small_sample && <span className="ml-2 text-xs text-muted">few questions</span>}
                    </span>
                    <span className="font-medium tabular-nums text-bad">−{row.marks_lost}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="card">
            <h3 className="font-medium">Answered best</h3>
            {report.strongest.length === 0 ? (
              <p className="hint mt-2">No area has enough questions to call a strength yet.</p>
            ) : (
              <ul className="mt-2 flex flex-col gap-2 text-sm">
                {report.strongest.map((row) => (
                  <li key={row.name} className="flex justify-between gap-3">
                    <span>{row.name}</span>
                    <span className="font-medium tabular-nums text-good">
                      {row.correct} of {row.attempted}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      )}

      {report.guesses.guesses > 0 && (
        <section className="card">
          <h3 className="font-medium">Guessing</h3>
          <p className="mt-1 text-sm">
            You marked {report.guesses.guesses} answers as guesses: {report.guesses.correct} right and{" "}
            {report.guesses.wrong} wrong. Guessing {report.guesses.net_marks >= 0 ? "gained" : "lost"} you{" "}
            <span className={`font-semibold ${report.guesses.net_marks >= 0 ? "text-good" : "text-bad"}`}>
              {Math.abs(report.guesses.net_marks)} marks
            </span>
            .
          </p>
        </section>
      )}

      {report.tagged ? (
        <>
          <Breakdown title="By topic" rows={report.by_topic} firstColumn="Topic" />
          <Breakdown title="By question type" rows={report.by_question_type} firstColumn="Question type" />
          <Breakdown title="By subtopic" rows={report.by_subtopic} firstColumn="Subtopic" />
        </>
      ) : (
        <p className="notice border-line bg-surface text-muted">
          Questions are not tagged by topic{config.ai_enabled ? "" : " because AI is switched off"}, so there
          is no topic breakdown for this mock.
        </p>
      )}

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">Question review</h2>
          {config.ai_enabled && (
            <label className="flex items-center gap-2 text-sm">
              Explanations in
              <select
                className="field w-auto"
                value={user.explanation_language}
                onChange={(event) => changeLanguage(event.target.value as ExplanationLanguage)}
              >
                <option value="english">English</option>
                <option value="hinglish">Hinglish</option>
              </select>
            </label>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              aria-pressed={filter === item.id}
              className={`btn btn-small ${filter === item.id ? "btn-primary" : ""}`}
              onClick={() => setFilter(item.id)}
            >
              {item.label}
            </button>
          ))}
          {topics.length > 0 && (
            <select className="field w-auto" value={topic} onChange={(event) => setTopic(event.target.value)}>
              <option value="">All topics</option>
              {topics.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          )}
          {types.length > 0 && (
            <select
              className="field w-auto"
              value={questionType}
              onChange={(event) => setQuestionType(event.target.value)}
            >
              <option value="">All question types</option>
              {types.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          )}
        </div>
        {shown.length === 0 && <p className="hint">No questions match this filter.</p>}
        <ul className="flex flex-col gap-3">
          {shown.map((question) => (
            <QuestionReview
              key={`${question.id}:${user.explanation_language}`}
              mockId={mock.id}
              question={question}
              aiEnabled={config.ai_enabled}
              onChanged={onQuestionChanged}
            />
          ))}
        </ul>
      </section>
    </div>
  );
}
