import { STATUS_LABELS } from "@/lib/api";

/* ---------- small pieces ---------- */

const STATUS_STYLES: Record<string, string> = {
  report_ready: "bg-correct-pale text-correct",
  failed: "bg-wrong-pale text-wrong",
  questions_ready: "bg-unsure-pale text-unsure",
  answers_ready: "bg-unsure-pale text-unsure",
};

export function StatusTag({ status }: { status: string }) {
  return (
    <span className={`tag ${STATUS_STYLES[status] ?? "bg-print-pale text-print"}`}>
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

export function ErrorNotice({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="notice border-wrong bg-wrong-pale text-wrong">
      {message}
    </p>
  );
}

export function Notes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null;
  return (
    <ul className="notice flex flex-col gap-1 border-unsure bg-unsure-pale text-unsure">
      {notes.map((note) => (
        <li key={note}>{note}</li>
      ))}
    </ul>
  );
}

/* ---------- the OMR bubble ---------- */

export type BubbleState = "empty" | "filled" | "right" | "wrong" | "faint";

const BUBBLE_STYLES: Record<BubbleState, string> = {
  empty: "border-print-line bg-sheet text-print",
  filled: "border-ink bg-ink text-white",
  right: "border-correct bg-correct text-white",
  wrong: "border-wrong bg-wrong text-white",
  faint: "border-rule bg-sheet text-ink-soft",
};

/** One answer bubble, as printed on an OMR sheet. Purely visual. */
export function Bubble({
  letter,
  state = "empty",
  size = "md",
}: {
  letter: string;
  state?: BubbleState;
  size?: "sm" | "md";
}) {
  const box = size === "sm" ? "h-6 w-6 text-[0.7rem]" : "h-9 w-9 text-sm";
  return (
    <span
      aria-hidden
      className={`inline-flex shrink-0 items-center justify-center rounded-full border-[1.5px] font-semibold uppercase ${box} ${BUBBLE_STYLES[state]}`}
    >
      {letter}
    </span>
  );
}

/** The wordmark: a row of four bubbles with one filled in. */
export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-2">
      <span aria-hidden className="flex gap-[3px]">
        {[0, 1, 2, 3].map((index) => (
          <span
            key={index}
            className={`h-2.5 w-2.5 rounded-full border-[1.5px] ${index === 1 ? "border-ink bg-ink" : "border-print"}`}
          />
        ))}
      </span>
      <span className="display text-xl">PrepMitra</span>
    </span>
  );
}

/* ---------- marks bar ---------- */

export interface MarksBarCounts {
  correct: number;
  wrong: number;
  skipped: number;
  ungraded?: number;
}

/** One bar for the whole paper: right, wrong and blank, in proportion. */
export function MarksBar({ counts, height = "h-3" }: { counts: MarksBarCounts; height?: string }) {
  const ungraded = counts.ungraded ?? 0;
  const total = counts.correct + counts.wrong + counts.skipped + ungraded;
  if (total === 0) return <div className={`${height} rounded-sm bg-desk`} />;
  const width = (value: number) => `${(value / total) * 100}%`;
  return (
    <div
      className={`flex ${height} w-full overflow-hidden rounded-sm border border-rule bg-sheet`}
      role="img"
      aria-label={`${counts.correct} correct, ${counts.wrong} wrong, ${counts.skipped} skipped${
        ungraded ? `, ${ungraded} not scored` : ""
      }`}
    >
      {counts.correct > 0 && <span className="bg-correct" style={{ width: width(counts.correct) }} />}
      {counts.wrong > 0 && <span className="bg-wrong" style={{ width: width(counts.wrong) }} />}
      {ungraded > 0 && <span className="bg-unsure-pale" style={{ width: width(ungraded) }} />}
    </div>
  );
}

/* ---------- sticky action bar ---------- */

/** The one next action, pinned to the bottom of the screen. */
export function ActionBar({ children }: { children: React.ReactNode }) {
  return (
    <>
      <div className="h-24" />
      <div className="fixed inset-x-0 bottom-0 z-10 border-t border-rule bg-sheet/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
          {children}
        </div>
      </div>
    </>
  );
}

/* ---------- question text ---------- */

/** Question text and options, in whichever languages the paper has. */
export function QuestionBody({
  textEn,
  textHi,
  options,
  bubble,
  note,
}: {
  textEn: string | null | undefined;
  textHi: string | null | undefined;
  options: Record<string, Record<string, string>>;
  bubble?: (key: string) => BubbleState;
  note?: (key: string) => string | null;
}) {
  return (
    <div className="flex max-w-[68ch] flex-col gap-3">
      {textEn && <p className="whitespace-pre-line">{textEn}</p>}
      {textHi && (
        <p className="whitespace-pre-line text-ink-soft" lang="hi">
          {textHi}
        </p>
      )}
      <ul className="flex flex-col gap-1.5">
        {["a", "b", "c", "d"].map((key) => {
          const option = options[key];
          if (!option) return null;
          const tail = note?.(key);
          return (
            <li key={key} className="flex items-start gap-2.5">
              <Bubble letter={key} size="sm" state={bubble ? bubble(key) : "empty"} />
              <span className="pt-px">
                {option.en ?? option.hi}
                {option.en && option.hi && (
                  <span className="text-ink-soft" lang="hi">
                    {" "}
                    / {option.hi}
                  </span>
                )}
                {tail && <span className="ml-2 text-sm font-semibold text-ink-soft">{tail}</span>}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
