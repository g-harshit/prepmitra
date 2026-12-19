"use client";

import type { Mock, Trends } from "@prepmitra/api-client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { StatusPill } from "@/components/ui";
import { api, errorMessage, formatDate, percent } from "@/lib/api";

function TrendTable({ trends }: { trends: Trends }) {
  if (trends.mocks.length < 2) return null;
  const topics = trends.by_topic.filter((series) => series.points.length >= 2);
  return (
    <section className="card">
      <h2 className="font-medium">Trends across your mocks</h2>
      <p className="hint mt-1">Accuracy on attempted questions, oldest mock first.</p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[28rem] text-sm">
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th className="py-2 pr-3 font-medium">Area</th>
              {trends.mocks.map((mock) => (
                <th key={mock.mock_id} className="px-2 py-2 text-right font-medium">
                  {mock.title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="border-b border-line">
              <td className="py-2 pr-3 font-medium">Score</td>
              {trends.mocks.map((mock) => (
                <td key={mock.mock_id} className="px-2 py-2 text-right tabular-nums">
                  {mock.score} / {mock.max_score}
                </td>
              ))}
            </tr>
            {topics.map((series) => (
              <tr key={series.name} className="border-b border-line last:border-0">
                <td className="py-2 pr-3">{series.name}</td>
                {trends.mocks.map((mock) => {
                  const point = series.points.find((p) => p.mock_id === mock.mock_id);
                  return (
                    <td key={mock.mock_id} className="px-2 py-2 text-right tabular-nums">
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

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Your mocks</h1>
          <p className="hint">Each analyzed mock is saved here with its report.</p>
        </div>
        <Link href="/mocks/new" className="btn btn-primary">
          Analyze a mock
        </Link>
      </div>

      {error && <p className="notice border-bad-soft bg-bad-soft text-bad">{error}</p>}
      {mocks === null && !error && <p className="hint">Loading…</p>}

      {mocks?.length === 0 && (
        <div className="card text-center">
          <p className="font-medium">No mocks yet</p>
          <p className="hint mt-1">Upload a mock paper PDF to get your first report.</p>
        </div>
      )}

      {mocks && mocks.length > 0 && (
        <ul className="flex flex-col gap-3">
          {mocks.map((mock) => (
            <li key={mock.id} className="card flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <Link href={`/mocks/${mock.id}`} className="font-medium hover:underline">
                  {mock.title || `${mock.paper_name} mock`}
                </Link>
                <p className="hint">
                  {mock.exam_name} · {mock.paper_name} · {formatDate(mock.created_at)}
                </p>
              </div>
              <div className="flex items-center gap-3">
                {mock.status === "report_ready" && mock.score !== null && (
                  <span className="text-sm font-semibold tabular-nums">
                    {mock.score} / {mock.max_score}
                  </span>
                )}
                <StatusPill status={mock.status} />
                <button className="btn btn-small btn-danger" onClick={() => remove(mock)}>
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {trends && <TrendTable trends={trends} />}
    </div>
  );
}
