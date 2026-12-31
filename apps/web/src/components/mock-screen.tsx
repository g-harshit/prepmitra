"use client";

import type { Mock } from "@prepmitra/api-client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AnswerSheet } from "@/components/answer-grid";
import { QuestionCheck } from "@/components/question-check";
import { ReportView } from "@/components/report-view";
import { ErrorNotice, Notes } from "@/components/ui";
import { api, errorMessage, formatDate } from "@/lib/api";

const WORKING: Record<string, { title: string; text: string }> = {
  extracting: {
    title: "Reading the questions",
    text: "A long paper can take a few minutes. Next, you check what was read.",
  },
  capturing_answers: {
    title: "Finding your answers",
    text: "Looking in the response sheet, then for tick marks on the paper. Next, you confirm them.",
  },
  analyzing: {
    title: "Scoring your answers",
    text: "Working out your marks and where they were lost. The report opens here when it is ready.",
  },
};

const STEPS = [
  { label: "Upload", statuses: ["created", "extracting"] },
  { label: "Check questions", statuses: ["questions_ready", "capturing_answers"] },
  { label: "Confirm answers", statuses: ["answers_ready", "analyzing"] },
  { label: "Report", statuses: ["report_ready"] },
];

function Steps({ status }: { status: string }) {
  const current = STEPS.findIndex((step) => step.statuses.includes(status));
  return (
    <ol className="flex items-center gap-1.5 text-sm" aria-label="Progress">
      {STEPS.map((step, index) => {
        const done = index < current;
        const active = index === current;
        return (
          <li key={step.label} className="flex items-center gap-1.5" aria-current={active ? "step" : undefined}>
            {index > 0 && <span className={`h-px w-3 sm:w-6 ${done || active ? "bg-ink" : "bg-rule"}`} />}
            <span
              className={`numerals flex h-6 w-6 items-center justify-center rounded-full border-[1.5px] text-xs ${
                active
                  ? "border-ink bg-ink text-white"
                  : done
                    ? "border-ink text-ink"
                    : "border-print-line text-print"
              }`}
            >
              {index + 1}
            </span>
            <span className={`${active ? "font-semibold" : "hidden text-ink-soft sm:inline"}`}>{step.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function MockScreen() {
  const id = useSearchParams().get("id") ?? "";
  const [mock, setMock] = useState<Mock | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.mock(id).then(setMock, (e) => setError(errorMessage(e)));
  }, [id]);

  useEffect(refresh, [refresh]);

  // While the worker is busy, ask for the status every two seconds.
  const working = mock !== null && mock.status in WORKING;
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(refresh, 2000);
    return () => window.clearInterval(timer);
  }, [working, refresh]);

  if (error && !mock) return <ErrorNotice message={error} />;
  if (!mock) return <p className="hint">Loading…</p>;

  const reportReady = mock.status === "report_ready";
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <Link href="/" className="btn btn-small btn-quiet -ml-2 self-start">
          Back to your mocks
        </Link>
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div>
            <h1 className="display text-3xl sm:text-4xl">{mock.title || `${mock.paper_name} mock`}</h1>
            <p className="hint mt-1">
              {mock.exam_name}, {mock.paper_name}
              {mock.provider_name ? `, by ${mock.provider_name}` : ""}. Uploaded {formatDate(mock.created_at)}.
            </p>
          </div>
          {!reportReady && mock.status !== "failed" && <Steps status={mock.status} />}
        </div>
      </div>

      {!reportReady && <Notes notes={mock.notes} />}

      {working && (
        <div className="sheet flex flex-col gap-3 p-6" role="status">
          <p className="display text-2xl">{WORKING[mock.status].title}</p>
          <div className="working-bar max-w-md" />
          <p className="text-ink-soft">{WORKING[mock.status].text}</p>
          <p className="hint">You can leave this page. The work carries on and the mock waits in your list.</p>
        </div>
      )}

      {mock.status === "failed" && (
        <div className="sheet flex flex-col gap-3 border-l-4 border-l-wrong p-6">
          <p className="display text-2xl">This mock could not be analyzed</p>
          <p>{mock.failure_reason}</p>
          <div className="flex flex-wrap gap-3">
            <button
              className="btn btn-primary"
              onClick={() => api.startMock(mock.id).then(setMock, (e) => setError(errorMessage(e)))}
            >
              Try again
            </button>
            <Link href="/mocks/new" className="btn">
              Upload it again
            </Link>
          </div>
          <p className="hint">Trying again uses the file you already uploaded.</p>
        </div>
      )}

      {mock.status === "created" && (
        <div className="sheet flex flex-col gap-3 p-6">
          <p className="display text-2xl">The upload did not finish</p>
          <div>
            <Link href="/mocks/new" className="btn">
              Upload the paper again
            </Link>
          </div>
        </div>
      )}

      {mock.status === "questions_ready" && <QuestionCheck mock={mock} onDone={setMock} />}
      {mock.status === "answers_ready" && <AnswerSheet mock={mock} onDone={setMock} />}
      {reportReady && <ReportView mock={mock} onMockChange={refresh} />}
    </div>
  );
}
