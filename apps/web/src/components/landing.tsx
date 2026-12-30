"use client";

import { useState } from "react";

import { Bubble, MarksBar, Wordmark } from "@/components/ui";

/*
 * The page a visitor sees before signing in.
 *
 * It is laid out as a marked paper read from top to bottom. The opening is one real
 * question the visitor can answer: whichever bubble they fill, the panel under it
 * shows what PrepMitra would read from that single answer. Below it, a ruled margin
 * runs down the page, as on an exam answer booklet, with the five things that happen
 * to an uploaded paper numbered in it. Every picture is drawn from pieces of the
 * product itself, with example figures.
 */

/* ---------- the question a visitor can answer ---------- */

const STATEMENTS = [
  "The President is elected by an electoral college, not directly by the people.",
  "Nominated members of Parliament vote in that election.",
  "The President can be impeached for violation of the Constitution.",
];

const OPTIONS = [
  { key: "a", text: "1 only" },
  { key: "b", text: "1 and 2 only" },
  { key: "c", text: "1 and 3 only" },
  { key: "d", text: "1, 2 and 3" },
] as const;
type OptionKey = (typeof OPTIONS)[number]["key"];
const CORRECT: OptionKey = "c";

interface Reading {
  statement: string;
  view: string;
  correction: string;
}

const TOOK_2_AS_TRUE: Reading = {
  statement: STATEMENTS[1],
  view: "You took this as true. It is false.",
  correction:
    "Only elected members of Parliament and of the state assemblies vote. Nominated members do not, though they do vote on impeachment.",
};
const TOOK_3_AS_FALSE: Reading = {
  statement: STATEMENTS[2],
  view: "You took this as false. It is true.",
  correction: "Article 61 gives exactly this ground: violation of the Constitution.",
};

const READINGS: Record<OptionKey, Reading[]> = {
  a: [TOOK_3_AS_FALSE],
  b: [TOOK_2_AS_TRUE, TOOK_3_AS_FALSE],
  c: [],
  d: [TOOK_2_AS_TRUE],
};

function TryOneQuestion() {
  const [chosen, setChosen] = useState<OptionKey | null>(null);
  const right = chosen === CORRECT;
  const readings = chosen ? READINGS[chosen] : [];

  return (
    <figure className="sheet w-full overflow-hidden">
      <div className="flex flex-col gap-4 p-5 sm:p-6">
        <figcaption className="flex items-baseline justify-between gap-3 border-b border-print-line pb-3">
          <span className="font-semibold">Try one question</span>
          <span className="hint">Written for this page</span>
        </figcaption>
        <p>Consider the following statements about the President of India:</p>
        <ol className="flex list-decimal flex-col gap-1.5 pl-5">
          {STATEMENTS.map((statement) => (
            <li key={statement}>{statement}</li>
          ))}
        </ol>
        <p>Which of the statements given above are correct?</p>
        <ul role="radiogroup" aria-label="Your answer" className="grid gap-1 sm:grid-cols-2">
          {OPTIONS.map((option) => {
            const picked = chosen === option.key;
            const state = !chosen
              ? "empty"
              : option.key === CORRECT
                ? "right"
                : picked
                  ? "wrong"
                  : "faint";
            return (
              <li key={option.key}>
                <button
                  role="radio"
                  aria-checked={picked}
                  className={`flex w-full cursor-pointer items-center gap-2.5 rounded-md px-2 py-2 text-left transition-colors hover:bg-desk ${
                    picked ? "bg-desk" : ""
                  }`}
                  onClick={() => setChosen(option.key)}
                >
                  <Bubble letter={option.key} state={state} />
                  <span>{option.text}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>

      {/* What one filled bubble tells PrepMitra. */}
      <div className="border-t border-dashed border-print-line bg-print-pale/40 p-5 sm:p-6" aria-live="polite">
        {chosen === null ? (
          <p className="text-ink-soft">
            Fill a bubble. A score would tell you whether you were right. See what else one answer gives away.
          </p>
        ) : (
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
              <span className={`score text-5xl ${right ? "text-correct" : "text-wrong"}`}>
                {right ? "+2" : "−0.67"}
              </span>
              <span className="text-ink-soft">
                marks, as UPSC would score it. Filed under Polity: the Executive, statement-based.
              </span>
            </div>
            {right ? (
              <p>
                Right, and all three statements taken the right way, so there is nothing to fix. Had you marked
                it as a guess, PrepMitra would still check the three statements with you.
              </p>
            ) : (
              <>
                <p className="font-semibold">
                  That one bubble shows {readings.length === 1 ? "a statement" : "two statements"} you took the
                  wrong way:
                </p>
                <ul className="flex flex-col gap-3">
                  {readings.map((reading) => (
                    <li key={reading.statement} className="border-l-4 border-wrong pl-3">
                      <p>{reading.statement}</p>
                      <p className="text-sm font-semibold text-wrong">{reading.view}</p>
                      <p className="text-sm text-ink-soft">{reading.correction}</p>
                    </li>
                  ))}
                </ul>
                <p className="text-sm text-ink-soft">
                  In PrepMitra each of these comes back as a ten-second true or false check, until you get it
                  right twice in a row.
                </p>
              </>
            )}
          </div>
        )}
      </div>
    </figure>
  );
}

/* ---------- small pictures for the five steps, drawn from the product ---------- */

function ReadPicture() {
  return (
    <figure className="sheet flex flex-col gap-3 p-4">
      <ul className="flex flex-col gap-1.5 pl-7 text-[0.95rem]">
        {[
          { key: "a", text: "Article 32" },
          { key: "b", text: "Article 226", ticked: true },
          { key: "c", text: "Article 136" },
          { key: "d", text: "Article 143" },
        ].map((option) => (
          <li key={option.key} className="relative flex items-center gap-2">
            <span className="text-ink-soft">({option.key})</span>
            <span>{option.text}</span>
            {option.ticked && (
              // A tick in blue pen, the way it is made on a printed paper.
              <svg aria-hidden viewBox="0 0 40 30" className="absolute -left-8 -top-1.5 h-7 w-9 text-[#2743c4]">
                <path
                  d="M4 17 C8 19 11 23 13 26 C18 15 26 7 37 3"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.6"
                  strokeLinecap="round"
                />
              </svg>
            )}
          </li>
        ))}
      </ul>
      <figcaption className="border-t border-print-line pt-2 text-sm">
        <span className="numerals mr-2">14</span>
        read as <strong className="font-semibold">(b)</strong>, from a pen mark
      </figcaption>
    </figure>
  );
}

function ScorePicture() {
  return (
    <figure className="flex flex-col gap-3">
      <p className="score text-6xl">
        84.89<span className="display ml-2 text-xl text-ink-soft">of 200</span>
      </p>
      <MarksBar counts={{ correct: 84, wrong: 61, skipped: 5 }} />
      <ul className="sheet divide-y divide-rule text-[0.95rem]">
        {[
          { name: "Geography: Physical Geography", lost: "−6.22" },
          { name: "Polity: Judiciary", lost: "−4.00" },
          { name: "Statement-based questions", lost: "−9.33" },
        ].map((row) => (
          <li key={row.name} className="flex items-center justify-between gap-3 px-3 py-2">
            <span>{row.name}</span>
            <span className="numerals text-lg text-wrong">{row.lost}</span>
          </li>
        ))}
      </ul>
      <figcaption className="hint">An example report.</figcaption>
    </figure>
  );
}

function BeliefPicture() {
  return (
    <figure className="sheet flex flex-col gap-4 p-4">
      <p className="text-lg leading-snug">Neap tides occur at full moon and new moon.</p>
      <div className="flex gap-2" aria-hidden>
        <span className="btn btn-small btn-primary">True</span>
        <span className="btn btn-small">False</span>
      </div>
      <figcaption className="notice border-wrong bg-wrong-pale text-wrong">
        <strong className="font-semibold">Not right. It is false.</strong> Neap tides come at the quarter moons.
        It returns tomorrow.
      </figcaption>
    </figure>
  );
}

function PracticePicture() {
  return (
    <figure className="flex flex-col gap-3">
      <ul className="flex flex-wrap gap-2">
        {[
          { name: "Physical Geography", detail: "6 questions, easier level" },
          { name: "Judiciary", detail: "5 questions, medium level" },
          { name: "World Geography", detail: "4 questions, harder level" },
        ].map((row) => (
          <li key={row.name} className="tag border border-rule bg-sheet font-medium">
            {row.name}
            <span className="text-ink-soft">{row.detail}</span>
          </li>
        ))}
      </ul>
      <figcaption className="hint">
        More questions where more marks went. Easier ones where your accuracy was lowest.
      </figcaption>
    </figure>
  );
}

const TREND = [
  { label: "Mock 1", score: 71 },
  { label: "Mock 2", score: 78 },
  { label: "Mock 3", score: 76 },
  { label: "Mock 4", score: 92 },
];

function TrendPicture() {
  const x = (index: number) => 20 + index * 86;
  const y = (score: number) => 100 - (score - 60) * 2.4;
  const points = TREND.map((point, index) => `${x(index)},${y(point.score)}`).join(" ");
  return (
    <figure className="flex flex-col gap-1">
      <svg viewBox="0 0 300 130" className="w-full max-w-sm" role="img" aria-label="Scores rising over four mocks: 71, 78, 76, 92">
        <polyline points={points} fill="none" stroke="var(--color-ink)" strokeWidth="2" />
        {TREND.map((point, index) => (
          <g key={point.label}>
            <circle cx={x(index)} cy={y(point.score)} r="5" fill="var(--color-sheet)" stroke="var(--color-ink)" strokeWidth="2" />
            <text x={x(index)} y={y(point.score) - 12} textAnchor="middle" className="numerals" fontSize="14" fill="var(--color-ink)">
              {point.score}
            </text>
            <text x={x(index)} y="124" textAnchor="middle" fontSize="11" fill="var(--color-ink-soft)">
              {point.label}
            </text>
          </g>
        ))}
      </svg>
      <figcaption className="hint">An example. Each topic gets its own line too.</figcaption>
    </figure>
  );
}

/* ---------- the five steps ---------- */

const STEPS = [
  {
    title: "It is read the way you left it",
    body: "Upload the PDF of any test series. Your answers are picked up from a response sheet, from the ticks you made in pen on the paper, or you tap them in. English, Hindi or both columns side by side.",
    picture: <ReadPicture />,
  },
  {
    title: "It is scored the way the exam scores",
    body: "Negative marking to the fraction, for the exam you chose. Then the marks are traced: which topics, which subtopics and which kinds of question took them. If the answer key is wrong, correct it and everything updates.",
    picture: <ScorePicture />,
  },
  {
    title: "Every wrong answer is taken apart",
    body: "The option you picked shows what you think of each statement in the question. PrepMitra lists the ones you took the wrong way, with the correct fact, and asks you again as true or false until you are right twice in a row.",
    picture: <BeliefPicture />,
  },
  {
    title: "You get a test on what cost you marks",
    body: "A short practice test on your weakest subtopics, at a level set by how you did in each. The questions are written by AI, and every one is solved a second time before it is allowed into a test.",
    picture: <PracticePicture />,
  },
  {
    title: "The next mock is measured against this one",
    body: "Scores and accuracy by topic, mock after mock, whichever coaching the papers came from. You see what is improving and what only feels like it is.",
    picture: <TrendPicture />,
  },
];

const ALSO = [
  {
    title: "An explanation for each wrong answer",
    body: "Why the right option is right and why each of the others is not. In English or Hinglish, your choice.",
  },
  {
    title: "What guessing did to your score",
    body: "Mark the answers you guessed. The report says how many marks guessing gained or cost you.",
  },
  {
    title: "Questions about the options you did not pick",
    body: "For any question, new ones on the ideas in its other options, so a mock teaches four things and not one.",
  },
  {
    title: "Your papers stay yours",
    body: "Your mocks and answers are visible only to you. Deleting a mock deletes its files.",
  },
];

/* ---------- the page ---------- */

export function Landing({ signIn }: { signIn: React.ReactNode }) {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-20 px-5 pb-20 pt-8 sm:gap-24">
      {/* Opening: the claim, and a question that proves it. */}
      <section className="grid items-start gap-10 md:grid-cols-[1fr_1.1fr]">
        <div className="flex flex-col gap-6 md:sticky md:top-8">
          <Wordmark />
          <h1 className="display text-[2.7rem] sm:text-[3.5rem]">
            One wrong bubble says more than your score does.
          </h1>
          <p className="max-w-[44ch] text-lg text-ink-soft">
            Upload any mock paper for UPSC or UPPCS Prelims, with your ticks still on it. PrepMitra scores it,
            shows where the marks went, and finds the exact statements you believe wrongly.
          </p>
          <div id="sign-in" className="flex scroll-mt-8 flex-col items-start gap-3">
            {signIn}
          </div>
        </div>
        <TryOneQuestion />
      </section>

      {/* What happens to a paper, in order, numbered in a ruled margin. */}
      <section className="flex flex-col gap-10">
        <h2 className="display max-w-[22ch] text-3xl sm:text-4xl">What happens to a paper you upload</h2>
        <ol className="flex flex-col border-l-2 border-print-line">
          {STEPS.map((step, index) => (
            <li
              key={step.title}
              className="relative grid gap-6 pb-14 pl-8 last:pb-2 sm:pl-12 md:grid-cols-[1.05fr_1fr] md:gap-12"
            >
              <span
                aria-hidden
                className="numerals absolute -left-[1.05rem] top-0 flex h-8 w-8 items-center justify-center rounded-full border-2 border-print bg-desk text-print"
              >
                {index + 1}
              </span>
              <div className="flex flex-col gap-2">
                <h3 className="display text-2xl">{step.title}</h3>
                <p className="max-w-[52ch] text-ink-soft">{step.body}</p>
              </div>
              <div className="max-w-md">{step.picture}</div>
            </li>
          ))}
        </ol>
      </section>

      <section className="flex flex-col gap-6">
        <h2 className="display text-3xl sm:text-4xl">Also in every report</h2>
        <dl className="grid gap-x-12 gap-y-6 sm:grid-cols-2">
          {ALSO.map((item) => (
            <div key={item.title} className="flex flex-col gap-1 border-t border-rule pt-4">
              <dt className="font-semibold">{item.title}</dt>
              <dd className="max-w-[48ch] text-ink-soft">{item.body}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="grid gap-8 border-t border-rule pt-10 md:grid-cols-[1fr_1fr]">
        <div className="flex flex-col gap-3">
          <h2 className="display text-3xl">Exams it knows</h2>
          <ul className="flex flex-col gap-1 text-lg">
            <li>UPSC Civil Services Prelims, GS Paper 1</li>
            <li>UPPCS Prelims, GS Paper 1</li>
          </ul>
          <p className="hint">Each with its own marking and topic list. You can ask for another once you are in.</p>
        </div>
        <div className="flex flex-col items-start gap-4">
          <h2 className="display text-3xl">Start with the last mock you took</h2>
          <p className="max-w-[46ch] text-ink-soft">
            The one already sitting on your desk with your ticks on it. It takes a few minutes to read.
          </p>
          <a href="#sign-in" className="btn btn-primary">
            Sign in and upload it
          </a>
        </div>
      </section>

      <footer className="hint max-w-[70ch]">
        The answer keys, explanations, statements and practice questions that PrepMitra writes come from AI.
        Answer keys are worked out twice and flagged where the two disagree. Statements and practice questions
        are solved a second time and dropped where the two disagree. Any of it can still be wrong, so check
        anything that surprises you against your notes. Practice questions are practice, not predictions of
        the exam.
      </footer>
    </main>
  );
}
