"use client";

import type { Mock } from "@prepmitra/api-client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AnswerGrid } from "@/components/answer-grid";
import { QuestionCheck } from "@/components/question-check";
import { ReportView } from "@/components/report-view";
import { ErrorNotice, Notes, StatusPill } from "@/components/ui";
import { api, errorMessage, formatDate } from "@/lib/api";

const WORKING = ["extracting", "capturing_answers", "analyzing"];
const WORKING_TEXT: Record<string, string> = {
  extracting: "Reading the questions from your paper. This usually takes under a minute.",
  capturing_answers: "Looking for your answers in the response sheet or as tick marks on the paper.",
  analyzing: "Scoring your answers and building the report.",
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
    <ol className="flex flex-wrap gap-2 text-xs">
      {STEPS.map((step, index) => (
        <li
          key={step.label}
          className={`pill ${
            index === current
              ? "bg-brand text-white"
              : index < current
                ? "bg-brand-soft text-brand"
                : "bg-canvas text-muted"
          }`}
        >
          {index + 1}. {step.label}
        </li>
      ))}
    </ol>
  );
}

export function MockScreen() {
  const { id } = useParams<{ id: string }>();
  const [mock, setMock] = useState<Mock | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.mock(id).then(setMock, (e) => setError(errorMessage(e)));
  }, [id]);

  useEffect(refresh, [refresh]);

  // While the worker is busy, ask for the status every two seconds.
  const working = mock !== null && WORKING.includes(mock.status);
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(refresh, 2000);
    return () => window.clearInterval(timer);
  }, [working, refresh]);

  if (error && !mock) return <ErrorNotice message={error} />;
  if (!mock) return <p className="hint">Loading…</p>;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <Link href="/" className="text-sm text-brand hover:underline">
          ← All mocks
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">{mock.title || `${mock.paper_name} mock`}</h1>
            <p className="hint">
              {mock.exam_name} · {mock.paper_name}
              {mock.provider_name ? ` · ${mock.provider_name}` : ""} · {formatDate(mock.created_at)}
            </p>
          </div>
          <StatusPill status={mock.status} />
        </div>
        {mock.status !== "failed" && <Steps status={mock.status} />}
      </div>

      {mock.status !== "report_ready" && <Notes notes={mock.notes} />}

      {working && (
        <div className="card flex items-center gap-3">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand border-t-transparent" />
          <p className="text-sm">{WORKING_TEXT[mock.status]}</p>
        </div>
      )}

      {mock.status === "failed" && (
        <div className="card flex flex-col gap-3">
          <p className="font-medium text-bad">This mock could not be analyzed</p>
          <p className="text-sm">{mock.failure_reason}</p>
          <div>
            <Link href="/mocks/new" className="btn">
              Upload again
            </Link>
          </div>
        </div>
      )}

      {mock.status === "created" && (
        <div className="card">
          <p className="text-sm">The upload did not finish. Start again from the upload page.</p>
        </div>
      )}

      {mock.status === "questions_ready" && <QuestionCheck mock={mock} onDone={setMock} />}
      {mock.status === "answers_ready" && <AnswerGrid mock={mock} onDone={setMock} />}
      {mock.status === "report_ready" && <ReportView mock={mock} onMockChange={refresh} />}
    </div>
  );
}
