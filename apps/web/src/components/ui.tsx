import { STATUS_LABELS } from "@/lib/api";

const STATUS_STYLES: Record<string, string> = {
  report_ready: "bg-good-soft text-good",
  failed: "bg-bad-soft text-bad",
  questions_ready: "bg-warn-soft text-warn",
  answers_ready: "bg-warn-soft text-warn",
};

export function StatusPill({ status }: { status: string }) {
  return (
    <span className={`pill ${STATUS_STYLES[status] ?? "bg-brand-soft text-brand"}`}>
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}

export function ErrorNotice({ message }: { message: string | null }) {
  if (!message) return null;
  return <p className="notice border-bad-soft bg-bad-soft text-bad">{message}</p>;
}

export function Notes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null;
  return (
    <ul className="notice flex flex-col gap-1 border-warn-soft bg-warn-soft text-warn">
      {notes.map((note) => (
        <li key={note}>{note}</li>
      ))}
    </ul>
  );
}

/** Question text and options, in whichever languages the paper has. */
export function QuestionBody({
  textEn,
  textHi,
  options,
  highlight,
}: {
  textEn: string | null | undefined;
  textHi: string | null | undefined;
  options: Record<string, Record<string, string>>;
  highlight?: (key: string) => string;
}) {
  return (
    <div className="flex flex-col gap-2 text-sm">
      {textEn && <p className="whitespace-pre-line">{textEn}</p>}
      {textHi && (
        <p className="whitespace-pre-line text-muted" lang="hi">
          {textHi}
        </p>
      )}
      <ul className="flex flex-col gap-1">
        {["a", "b", "c", "d"].map((key) => {
          const option = options[key];
          if (!option) return null;
          return (
            <li key={key} className={`rounded-md px-2 py-1 ${highlight ? highlight(key) : ""}`}>
              <span className="font-medium">({key})</span> {option.en ?? option.hi}
              {option.en && option.hi && (
                <span className="text-muted" lang="hi">
                  {" "}
                  / {option.hi}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
