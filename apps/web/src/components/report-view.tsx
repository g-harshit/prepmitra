"use client";

import type { ExplanationLanguage, GroupRow, Mock, Question, Report } from "@prepmitra/api-client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { BeliefsBoard } from "@/components/beliefs";
import { PracticePanel } from "@/components/practice-panel";
import { QuestionReview } from "@/components/question-review";
import { useSession } from "@/components/session";
import { ErrorNotice, MarksBar, Notes } from "@/components/ui";
import { ANSWER_SOURCE_LABELS, api, errorMessage, KEY_SOURCE_LABELS, percent } from "@/lib/api";

/* ---------- breakdown rows ---------- */

function BreakdownRow({ row, indent }: { row: GroupRow; indent?: boolean }) {
  return (
    <div
      className={`grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1.5 px-4 py-3 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_4.5rem_5rem] ${
        indent ? "bg-desk/50 pl-8" : ""
      }`}
    >
      <div className="min-w-0">
        <span className={indent ? "" : "font-semibold"}>{row.name}</span>
        {row.small_sample && <span className="hint ml-2">only {row.total}</span>}
      </div>
      <div className="numerals text-right text-lg sm:order-last">
        {row.marks_lost > 0 ? <span className="text-wrong">−{row.marks_lost}</span> : <span className="text-ink-soft">0</span>}
      </div>
      <div className="col-span-2 flex items-center gap-3 sm:col-span-1">
        <div className="min-w-0 flex-1">
          <MarksBar counts={row} height="h-2.5" />
        </div>
        <span className="hint w-28 shrink-0 tabular-nums">
          {row.correct} right, {row.wrong} wrong
        </span>
      </div>
      <div className="numerals hidden text-right text-ink-soft sm:block">{percent(row.accuracy)}</div>
    </div>
  );
}

function BreakdownHeader({ first }: { first: string }) {
  return (
    <div className="hidden grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_4.5rem_5rem] gap-x-4 border-b border-rule px-4 py-2 text-sm font-semibold text-ink-soft sm:grid">
      <span>{first}</span>
      <span>Right, wrong and blank</span>
      <span className="text-right">Accuracy</span>
      <span className="text-right">Marks lost</span>
    </div>
  );
}

function TopicBreakdown({ report }: { report: Report }) {
  const [open, setOpen] = useState<string | null>(report.by_topic[0]?.name ?? null);
  return (
    <div className="sheet">
      <BreakdownHeader first="Topic" />
      <ul className="divide-y divide-rule">
        {report.by_topic.map((topic) => {
          const children = report.by_subtopic
            .filter((row) => row.name.startsWith(`${topic.name} > `))
            .map((row) => ({ ...row, name: row.name.slice(topic.name.length + 3) }));
          const isOpen = open === topic.name;
          return (
            <li key={topic.name}>
              <button
                className="block w-full text-left"
                aria-expanded={isOpen}
                disabled={children.length === 0}
                onClick={() => setOpen(isOpen ? null : topic.name)}
              >
                <BreakdownRow row={topic} />
              </button>
              {isOpen && children.length > 0 && (
                <ul className="divide-y divide-rule border-t border-rule">
                  {children.map((child) => (
                    <li key={child.name}>
                      <BreakdownRow row={child} indent />
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* ---------- question navigator ---------- */

const CHIP: Record<string, string> = {
  correct: "border-correct bg-correct-pale text-correct",
  wrong: "border-wrong bg-wrong text-white",
  skipped: "border-print-line bg-sheet text-ink-soft",
  ungraded: "border-unsure bg-unsure-pale text-unsure",
};

function Navigator({ questions, onPick }: { questions: Question[]; onPick: (number: number) => void }) {
  return (
    <div className="sheet flex flex-col gap-3 border-t-4 border-t-print p-4">
      <ul className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-ink-soft">
        <li className="flex items-center gap-1.5">
          <span className={`inline-block h-3.5 w-3.5 rounded-full border-[1.5px] ${CHIP.correct}`} /> right
        </li>
        <li className="flex items-center gap-1.5">
          <span className={`inline-block h-3.5 w-3.5 rounded-full border-[1.5px] ${CHIP.wrong}`} /> wrong
        </li>
        <li className="flex items-center gap-1.5">
          <span className={`inline-block h-3.5 w-3.5 rounded-full border-[1.5px] ${CHIP.skipped}`} /> blank
        </li>
        <li>Tap a number to open that question.</li>
      </ul>
      <ol className="flex flex-wrap gap-1.5">
        {questions.map((question) => (
          <li key={question.id}>
            <button
              className={`numerals flex h-9 w-9 items-center justify-center rounded-full border-[1.5px] text-sm ${
                CHIP[question.outcome ?? "ungraded"] ?? CHIP.ungraded
              }`}
              aria-label={`Question ${question.number}, ${question.outcome ?? "not scored"}`}
              onClick={() => onPick(question.number)}
            >
              {question.number}
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

/* ---------- the report ---------- */

const FILTERS = [
  { id: "wrong", label: "Wrong" },
  { id: "skipped", label: "Blank" },
  { id: "guessed", label: "Guessed" },
  { id: "correct", label: "Right" },
  { id: "all", label: "All" },
] as const;
type FilterId = (typeof FILTERS)[number]["id"];

const TABS = [
  { id: "overview", label: "Where marks went" },
  { id: "beliefs", label: "Beliefs to fix" },
  { id: "topics", label: "Topics" },
  { id: "types", label: "Question types" },
  { id: "questions", label: "Questions" },
] as const;
type TabId = (typeof TABS)[number]["id"];

/** Shown where the topic analysis would be, when some questions have no topic yet. */
function AnalysisMissing({
  report,
  aiEnabled,
  aiNote,
  onRun,
}: {
  report: Report;
  aiEnabled: boolean;
  aiNote: string;
  onRun: () => Promise<void>;
}) {
  const [starting, setStarting] = useState(false);
  const none = !report.tagged;
  const count = `${report.untagged} ${report.untagged === 1 ? "question is" : "questions are"}`;

  async function run() {
    setStarting(true);
    await onRun();
    setStarting(false);
  }

  return (
    <div className="sheet flex max-w-[68ch] flex-col gap-3 border-l-4 border-l-unsure p-5">
      <h2 className="display text-2xl">
        {none ? "This report has your score, but not the analysis yet" : `${count} not sorted by topic yet`}
      </h2>
      {aiEnabled ? (
        <>
          <p className="text-ink-soft">
            {none
              ? "This mock was scored while AI was off. Run the analysis to see which topics, subtopics and question types cost you marks, with an explanation for every answer you got wrong."
              : "The AI service did not answer for these questions. Run the analysis again to sort the rest."}
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn btn-primary" onClick={run} disabled={starting}>
              {none ? "Run the analysis" : "Sort the remaining questions"}
            </button>
            <p className="hint">Takes a few minutes. Your answers and score stay as they are.</p>
          </div>
        </>
      ) : (
        <>
          <p className="text-ink-soft">
            Sorting questions by topic, subtopic and question type is done by AI, and so are the
            explanations and practice questions. Until AI is on, this report stops at the score and the
            answer check.
          </p>
          {aiNote && <p className="font-semibold">{aiNote}</p>}
          <p className="hint">
            Once AI is on, open this mock again and run the analysis from here. The paper does not need
            uploading again.
          </p>
        </>
      )}
    </div>
  );
}

export function ReportView({ mock, onMockChange }: { mock: Mock; onMockChange: () => void }) {
  const { user, setUser, config } = useSession();
  const [report, setReport] = useState<Report | null>(null);
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [tab, setTab] = useState<TabId>("overview");
  const [filter, setFilter] = useState<FilterId>("wrong");
  const [topic, setTopic] = useState("");
  const [questionType, setQuestionType] = useState("");
  const pendingJump = useRef<number | null>(null);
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

  const active = useMemo(() => (questions ?? []).filter((q) => !q.excluded), [questions]);
  const shown = useMemo(() => {
    return active.filter((q) => {
      if (filter === "guessed" && !q.response?.guessed) return false;
      if (filter !== "all" && filter !== "guessed" && q.outcome !== filter) return false;
      if (topic && q.topic !== topic) return false;
      if (questionType && q.question_type !== questionType) return false;
      return true;
    });
  }, [active, filter, topic, questionType]);

  // After a tap in the navigator, show every question and scroll to the one picked.
  const scrollToQuestion = useCallback((number: number): boolean => {
    const element = document.getElementById(`question-${number}`);
    if (!element) return false;
    element.scrollIntoView({ block: "start" });
    element.focus({ preventScroll: true });
    return true;
  }, []);

  useEffect(() => {
    if (pendingJump.current === null) return;
    if (scrollToQuestion(pendingJump.current)) pendingJump.current = null;
  }, [shown, scrollToQuestion]);

  function pick(number: number) {
    if (scrollToQuestion(number)) return;
    pendingJump.current = number;
    setFilter("all");
    setTopic("");
    setQuestionType("");
  }

  async function runAnalysis() {
    try {
      await api.runAnalysis(mock.id);
      onMockChange();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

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
  const analysisMissing = (
    <AnalysisMissing
      report={report}
      aiEnabled={config.ai_enabled}
      aiNote={config.ai_note ?? ""}
      onRun={runAnalysis}
    />
  );
  const topics = report.by_topic.map((row) => row.name).filter((name) => name !== "Untagged");
  const types = report.by_question_type.map((row) => row.name).filter((name) => name !== "Untagged");
  const gained = summary.marks_gained;
  const countFor: Record<FilterId, number> = {
    wrong: summary.wrong,
    skipped: summary.skipped,
    guessed: report.guesses.guesses,
    correct: summary.correct,
    all: active.length,
  };

  return (
    <div className="flex flex-col gap-7">
      <ErrorNotice message={error} />

      {/* Score */}
      <section className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end gap-x-8 gap-y-2">
          <p className="score text-[5rem] sm:text-[6.5rem]">
            {summary.score}
            <span className="display ml-3 text-3xl text-ink-soft">of {summary.max_score}</span>
          </p>
          <p className="max-w-[34ch] pb-3 text-ink-soft">
            {gained} marks from {summary.correct} right, minus {summary.marks_lost} for {summary.wrong} wrong.{" "}
            {summary.skipped} left blank.
          </p>
        </div>
        <MarksBar counts={summary} height="h-4" />
        <dl className="flex flex-wrap gap-x-8 gap-y-2 text-sm">
          <div className="flex items-baseline gap-2">
            <dt className="flex items-center gap-1.5 text-ink-soft">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-correct" /> Right
            </dt>
            <dd className="numerals text-lg">{summary.correct}</dd>
          </div>
          <div className="flex items-baseline gap-2">
            <dt className="flex items-center gap-1.5 text-ink-soft">
              <span className="inline-block h-2.5 w-2.5 rounded-sm bg-wrong" /> Wrong
            </dt>
            <dd className="numerals text-lg">{summary.wrong}</dd>
          </div>
          <div className="flex items-baseline gap-2">
            <dt className="flex items-center gap-1.5 text-ink-soft">
              <span className="inline-block h-2.5 w-2.5 rounded-sm border border-rule bg-sheet" /> Blank
            </dt>
            <dd className="numerals text-lg">{summary.skipped}</dd>
          </div>
          <div className="flex items-baseline gap-2">
            <dt className="text-ink-soft">Right out of attempted</dt>
            <dd className="numerals text-lg">{percent(summary.accuracy)}</dd>
          </div>
        </dl>
        {summary.ungraded > 0 && (
          <p className="notice border-unsure bg-unsure-pale text-unsure">
            {summary.ungraded} questions have no answer in the key, so they are not scored. Open Questions and
            set the right option for each.
          </p>
        )}
        {report.flagged_key_answers > 0 && (
          <p className="notice border-unsure bg-unsure-pale text-unsure">
            AI was unsure of {report.flagged_key_answers} answers in the key. They are marked “Check the key”
            under Questions. Correct any that are wrong and the score updates.
          </p>
        )}
        <Notes notes={report.notes} />
      </section>

      {/* Tabs */}
      <div role="tablist" aria-label="Report sections" className="flex gap-1 overflow-x-auto border-b border-rule">
        {TABS.map((item) => (
          <button
            key={item.id}
            role="tab"
            aria-selected={tab === item.id}
            className={`-mb-px shrink-0 border-b-[3px] px-3 py-2.5 font-semibold ${
              tab === item.id ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"
            }`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <section className="flex flex-col gap-7">
          {report.tagged ? (
            <div className="grid gap-7 md:grid-cols-[1.3fr_1fr]">
              <div className="flex flex-col gap-3">
                <h2 className="display text-2xl">Cost you the most marks</h2>
                {report.weakest.length === 0 ? (
                  <p className="text-ink-soft">No area lost marks in this mock.</p>
                ) : (
                  <ol className="sheet divide-y divide-rule">
                    {report.weakest.map((row) => (
                      <li key={row.name} className="flex items-center justify-between gap-4 px-4 py-3">
                        <div className="min-w-0">
                          <p className="font-semibold">{row.name.replace(" > ", ": ")}</p>
                          <p className="hint">
                            {row.wrong} wrong of {row.attempted} attempted
                            {row.small_sample ? `, from only ${row.total} ${row.total === 1 ? "question" : "questions"}` : ""}
                          </p>
                        </div>
                        <span className="numerals text-2xl text-wrong">−{row.marks_lost}</span>
                      </li>
                    ))}
                  </ol>
                )}
                <button className="btn btn-small self-start" onClick={() => setTab("topics")}>
                  See every topic
                </button>
              </div>
              <div className="flex flex-col gap-3">
                <h2 className="display text-2xl">Answered best</h2>
                {report.strongest.length === 0 ? (
                  <p className="text-ink-soft">
                    No area has enough questions to call a strength yet. This fills in as you add mocks.
                  </p>
                ) : (
                  <ul className="sheet divide-y divide-rule">
                    {report.strongest.map((row) => (
                      <li key={row.name} className="flex items-center justify-between gap-4 px-4 py-3">
                        <p className="font-semibold">{row.name.replace(" > ", ": ")}</p>
                        <span className="numerals text-lg text-correct">
                          {row.correct} of {row.attempted}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          ) : (
            analysisMissing
          )}
          {report.tagged && report.untagged > 0 && analysisMissing}

          {report.tagged && <PracticePanel mock={mock} aiEnabled={config.ai_enabled} />}

          {report.guesses.guesses > 0 && (
            <div className="flex flex-col gap-1">
              <h2 className="display text-2xl">
                Guessing {report.guesses.net_marks >= 0 ? "gained" : "cost"} you{" "}
                {Math.abs(report.guesses.net_marks)} marks
              </h2>
              <p className="text-ink-soft">
                You marked {report.guesses.guesses} {report.guesses.guesses === 1 ? "answer" : "answers"} as a
                guess: {report.guesses.correct} right and {report.guesses.wrong} wrong.
              </p>
            </div>
          )}

          <p className="hint">
            Answer key: {(KEY_SOURCE_LABELS[report.key_source] ?? report.key_source).toLowerCase()}. Your
            answers: {(ANSWER_SOURCE_LABELS[report.answers_source] ?? report.answers_source).toLowerCase()}.
            {report.excluded > 0 ? ` ${report.excluded} questions left out.` : ""} Each right answer is worth{" "}
            {report.marking.marks_per_question} marks and each wrong one takes off{" "}
            {report.marking.penalty_per_wrong}.
          </p>
        </section>
      )}

      {tab === "beliefs" && <BeliefsBoard mockId={mock.id} aiEnabled={config.ai_enabled} />}

      {tab === "topics" &&
        (report.tagged ? (
          <section className="flex flex-col gap-3">
            <p className="hint">Sorted by marks lost. Open a topic to see its subtopics.</p>
            <TopicBreakdown report={report} />
          </section>
        ) : (
          analysisMissing
        ))}

      {tab === "types" &&
        (report.tagged ? (
          <section className="flex flex-col gap-3">
            <p className="hint">Sorted by marks lost.</p>
            <div className="sheet">
              <BreakdownHeader first="Question type" />
              <ul className="divide-y divide-rule">
                {report.by_question_type.map((row) => (
                  <li key={row.name}>
                    <BreakdownRow row={row} />
                  </li>
                ))}
              </ul>
            </div>
          </section>
        ) : (
          analysisMissing
        ))}

      {tab === "questions" && (
        <section className="flex flex-col gap-4">
          <Navigator questions={active} onPick={pick} />
          <div className="flex flex-wrap items-center gap-2">
            {FILTERS.map((item) => (
              <button
                key={item.id}
                aria-pressed={filter === item.id}
                className={`btn btn-small ${filter === item.id ? "btn-primary" : ""}`}
                onClick={() => setFilter(item.id)}
              >
                {item.label} <span className="font-normal opacity-70">{countFor[item.id]}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {topics.length > 0 && (
              <select
                aria-label="Topic"
                className="field w-auto"
                value={topic}
                onChange={(event) => setTopic(event.target.value)}
              >
                <option value="">Every topic</option>
                {topics.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            )}
            {types.length > 0 && (
              <select
                aria-label="Question type"
                className="field w-auto"
                value={questionType}
                onChange={(event) => setQuestionType(event.target.value)}
              >
                <option value="">Every question type</option>
                {types.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            )}
            {config.ai_enabled && (
              <label className="ml-auto flex items-center gap-2 text-sm text-ink-soft">
                Explain in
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
          {shown.length === 0 && <p className="text-ink-soft">No questions match. Try another filter.</p>}
          <ul className="flex flex-col gap-4">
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
      )}
    </div>
  );
}
