"use client";

import type { Mock, Trends } from "@prepmitra/api-client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorNotice, StatusTag } from "@/components/ui";
import { api, errorMessage, formatDate, percent } from "@/lib/api";
import { mockHref } from "@/lib/links";

const NEXT_STEP: Record<string, string> = {
  questions_ready: "Check the questions",
  answers_ready: "Confirm your answers",
  report_ready: "Open the report",
  failed: "See what went wrong",
};

function ScoreLine({ trends }: { trends: Trends }) {
  const points = trends.mocks.filter((mock) => mock.max_score > 0);
  if (points.length < 2) return null;
  const width = 320;
  const height = 72;
  const share = (index: number) => Math.max(0, points[index].score / points[index].max_score);
  const x = (index: number) => 6 + (index * (width - 12)) / (points.length - 1);
  const y = (index: number) => height - 8 - share(index) * (height - 16);
  const path = points.map((_, index) => `${index === 0 ? "M" : "L"}${x(index)} ${y(index)}`).join(" ");
  const first = share(0);
  const last = share(points.length - 1);
  const change = Math.round((last - first) * 100);
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-ink-soft sm:text-right">
        Score as a share of maximum marks, over {points.length} mocks:{" "}
        <span className={`font-semibold ${change >= 0 ? "text-correct" : "text-wrong"}`}>
          {change >= 0 ? "up" : "down"} {Math.abs(change)} points
        </span>{" "}
        since the first.
      </p>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-[72px] w-full max-w-xs sm:ml-auto" role="img" aria-label="Score trend">
        <line x1="0" x2={width} y1={height - 8} y2={height - 8} stroke="var(--color-rule)" />
        <path d={path} fill="none" stroke="var(--color-ink)" strokeWidth="2" strokeLinejoin="round" />
        {points.map((point, index) => (
          <circle
            key={point.mock_id}
            cx={x(index)}
            cy={y(index)}
            r={index === points.length - 1 ? 5 : 3.5}
            fill={index === points.length - 1 ? "var(--color-ink)" : "var(--color-sheet)"}
            stroke="var(--color-ink)"
            strokeWidth="1.5"
          />
        ))}
      </svg>
    </div>
  );
}

function TopicTrends({ trends }: { trends: Trends }) {
  const topics = trends.by_topic.filter((series) => series.points.length >= 2);
  if (trends.mocks.length < 2 || topics.length === 0) return null;
  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="display text-2xl">Accuracy by topic, mock by mock</h2>
        <p className="hint">Share of attempted questions you got right. Oldest mock on the left.</p>
      </div>
      <div className="sheet overflow-x-auto">
        <table className="w-full min-w-[30rem] text-[0.95rem]">
          <thead>
            <tr className="border-b border-rule text-left text-sm text-ink-soft">
              <th className="px-4 py-2.5 font-semibold">Topic</th>
              {trends.mocks.map((mock) => (
                <th key={mock.mock_id} className="px-3 py-2.5 text-right font-semibold">
                  {mock.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {topics.map((series) => (
              <tr key={series.name} className="border-b border-rule last:border-0">
                <td className="px-4 py-2.5">{series.name}</td>
                {trends.mocks.map((mock) => {
                  const point = series.points.find((p) => p.mock_id === mock.mock_id);
                  return (
                    <td key={mock.mock_id} className="numerals px-3 py-2.5 text-right">
                      {point ? percent(point.accuracy) : "–"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function FirstMock() {
  const steps = [
    ["Upload the mock paper", "A PDF from any test provider. Add the answer key and your response sheet if you have them."],
    ["Check what was read", "Fix any question that came out wrong, then confirm the answers you marked."],
    ["Read the report", "Your score with negative marking, and the topics and question types that cost you marks."],
  ];
  return (
    <section className="sheet flex flex-col gap-6 p-6 sm:p-8">
      <div className="flex flex-col gap-2">
        <h2 className="display text-3xl">Analyze your first mock</h2>
        <p className="max-w-[52ch] text-ink-soft">It takes about three minutes of your time for a 100-question paper.</p>
      </div>
      <ol className="grid gap-5 sm:grid-cols-3">
        {steps.map(([title, text], index) => (
          <li key={title} className="flex flex-col gap-1 border-t-2 border-print-line pt-3">
            <span className="numerals text-2xl text-print">{index + 1}</span>
            <span className="font-semibold">{title}</span>
            <span className="hint">{text}</span>
          </li>
        ))}
      </ol>
      <div>
        <Link href="/mocks/new" className="btn btn-primary">
          Upload a mock paper
        </Link>
      </div>
    </section>
  );
}

export default function Dashboard() {
  const [mocks, setMocks] = useState<Mock[] | null>(null);
  const [trends, setTrends] = useState<Trends | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api.mocks(), api.trends()]).then(
      ([loadedMocks, loadedTrends]) => {
        setMocks(loadedMocks);
        setTrends(loadedTrends);
      },
      (e) => setError(errorMessage(e)),
    );
  }, []);

  useEffect(load, [load]);

  async function remove(mock: Mock) {
    const name = mock.title || "this mock";
    if (!window.confirm(`Delete ${name}? Its files and results are removed and cannot be recovered.`)) return;
    try {
      await api.deleteMock(mock.id);
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  if (error && !mocks) return <ErrorNotice message={error} />;
  if (!mocks) return <p className="hint">Loading your mocks…</p>;
  if (mocks.length === 0) return <FirstMock />;

  const latest = mocks.find((mock) => mock.status === "report_ready" && mock.score !== null);

  return (
    <div className="flex flex-col gap-9">
      <ErrorNotice message={error} />

      <section className="flex flex-wrap items-end justify-between gap-6">
        {latest ? (
          <div className="flex flex-col gap-1">
            <p className="text-sm text-ink-soft">
              Latest report: {latest.title || `${latest.paper_name} mock`}, {formatDate(latest.created_at)}
            </p>
            <p className="score text-[4.2rem]">
              {latest.score}
              <span className="display ml-3 text-2xl text-ink-soft">of {latest.max_score}</span>
            </p>
            <Link href={mockHref(latest.id)} className="btn btn-small btn-quiet -ml-2 self-start">
              Open this report
            </Link>
          </div>
        ) : (
          <h1 className="display text-3xl">Your mocks</h1>
        )}
        <div className="flex flex-col items-start gap-4 sm:items-end">
          {trends && <ScoreLine trends={trends} />}
          <Link href="/mocks/new" className="btn btn-primary">
            Analyze a mock
          </Link>
        </div>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="display text-2xl">All mocks</h2>
        <ul className="sheet divide-y divide-rule">
          {mocks.map((mock) => {
            const ready = mock.status === "report_ready" && mock.score !== null && mock.max_score;
            return (
              <li key={mock.id} className="flex flex-wrap items-center gap-x-5 gap-y-2 px-4 py-3.5">
                <div className="min-w-0 flex-1 basis-56">
                  <Link href={mockHref(mock.id)} className="font-semibold underline-offset-4 hover:underline">
                    {mock.title || `${mock.paper_name} mock`}
                  </Link>
                  <p className="hint">
                    {mock.paper_name}, {formatDate(mock.created_at)}
                  </p>
                </div>
                {ready ? (
                  <p className="numerals w-28 text-right text-xl">
                    {mock.score}
                    <span className="ml-1 text-sm font-semibold text-ink-soft">/ {mock.max_score}</span>
                  </p>
                ) : (
                  <StatusTag status={mock.status} />
                )}
                <div className="flex items-center gap-1">
                  {NEXT_STEP[mock.status] && (
                    <Link href={mockHref(mock.id)} className="btn btn-small">
                      {NEXT_STEP[mock.status]}
                    </Link>
                  )}
                  <button className="btn btn-small btn-quiet" onClick={() => remove(mock)}>
                    Delete
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      {trends && <TopicTrends trends={trends} />}
    </div>
  );
}
