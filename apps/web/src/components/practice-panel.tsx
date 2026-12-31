"use client";

import type { Mock, PracticeSetSummary } from "@prepmitra/api-client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ErrorNotice } from "@/components/ui";
import { api, errorMessage, formatDate } from "@/lib/api";
import { practiceHref } from "@/lib/links";

const SIZES = [10, 15, 20];

function resultText(set: PracticeSetSummary): string {
  if (set.status === "finished") return `${set.correct} of ${set.questions} right`;
  if (set.status === "ready") return "Not finished";
  if (set.status === "failed") return "Could not be prepared";
  return "Being prepared";
}

/** Practice tests already made, newest first. For one mock, or all of them. */
export function PracticeList({ mockId, empty }: { mockId?: string; empty?: string }) {
  const [sets, setSets] = useState<PracticeSetSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.practiceSets(mockId).then(setSets, (e) => setError(errorMessage(e)));
  }, [mockId]);

  if (error) return <ErrorNotice message={error} />;
  if (!sets) return mockId ? null : <p className="hint">Loading…</p>;
  if (sets.length === 0) return empty ? <p className="text-ink-soft">{empty}</p> : null;
  return (
    <ul className="sheet divide-y divide-rule">
      {sets.map((set) => (
        <li key={set.id}>
          <Link
            href={practiceHref(set.id)}
            className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 hover:bg-desk"
          >
            <span className="min-w-0">
              <span className="block font-semibold">{set.title}</span>
              <span className="hint block">
                {set.exam_name}. {set.questions || set.size} questions. Made {formatDate(set.created_at)}.
              </span>
            </span>
            <span className={`numerals text-lg ${set.status === "finished" ? "" : "text-ink-soft"}`}>
              {resultText(set)}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** On a mock's report: make a practice test on the subtopics that cost the most marks. */
export function PracticePanel({ mock, aiEnabled }: { mock: Mock; aiEnabled: boolean }) {
  const router = useRouter();
  const [size, setSize] = useState(15);
  const [making, setMaking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function make() {
    setMaking(true);
    setError(null);
    try {
      const made = await api.createPracticeSet({ mock_id: mock.id, size });
      router.push(practiceHref(made.id));
    } catch (e) {
      setError(errorMessage(e));
      setMaking(false);
    }
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className="display text-2xl">Practise what cost you marks</h2>
      <div className="sheet flex flex-col gap-4 p-5">
        <p className="max-w-[62ch]">
          A short test on the subtopics above, with more questions where you lost more marks and easier ones
          where your accuracy was lowest. You get the answers and an explanation for every question at the end.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <div role="radiogroup" aria-label="Number of questions" className="flex gap-1.5">
            {SIZES.map((value) => (
              <button
                key={value}
                role="radio"
                aria-checked={size === value}
                className={`btn btn-small ${size === value ? "btn-primary" : ""}`}
                onClick={() => setSize(value)}
              >
                {value} questions
              </button>
            ))}
          </div>
          <button className="btn btn-primary" disabled={making} onClick={make}>
            {making ? "Making the test…" : "Make a practice test"}
          </button>
        </div>
        <ErrorNotice message={error} />
        <p className="hint max-w-[62ch]">
          The questions are written by AI, and each one is solved a second time before it is used. They are
          practice, not predictions of the exam.
          {aiEnabled ? "" : " AI is switched off here, so a test can only use questions already written."}
        </p>
      </div>
      <PracticeList mockId={mock.id} />
    </section>
  );
}
