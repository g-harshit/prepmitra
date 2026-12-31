"use client";

import type { Exam, FileKind } from "@prepmitra/api-client";
import { uploadFile } from "@prepmitra/api-client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useState } from "react";

import { useSession } from "@/components/session";
import { ActionBar, ErrorNotice } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { mockHref } from "@/lib/links";

const LAST_PAPER_KEY = "prepmitra:last-paper";

function readLastPaper(): string | null {
  try {
    return window.localStorage.getItem(LAST_PAPER_KEY);
  } catch {
    return null;
  }
}

function rememberPaper(paperId: string) {
  try {
    window.localStorage.setItem(LAST_PAPER_KEY, paperId);
  } catch {
    // Remembering the last exam is a convenience only.
  }
}

function fileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** A place to drop or choose one PDF. */
function DropZone({
  title,
  help,
  file,
  onChange,
  maxMb,
  large,
}: {
  title: string;
  help: string;
  file: File | null;
  onChange: (file: File | null) => void;
  maxMb: number;
  large?: boolean;
}) {
  const inputId = useId();
  const [over, setOver] = useState(false);
  const [refused, setRefused] = useState<string | null>(null);
  const tooLarge = file !== null && file.size > maxMb * 1024 * 1024;

  function take(candidate: File | undefined) {
    if (!candidate) return;
    const isPdf = candidate.type === "application/pdf" || candidate.name.toLowerCase().endsWith(".pdf");
    if (!isPdf) {
      setRefused(`${candidate.name} is not a PDF.`);
      return;
    }
    setRefused(null);
    onChange(candidate);
  }

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        take(event.dataTransfer.files[0]);
      }}
      className={`flex flex-col gap-2 rounded-md border-[1.5px] border-dashed px-4 transition-colors ${
        large && !file ? "py-7" : "py-4"
      } ${over ? "border-ink bg-print-pale" : file ? "border-ink bg-sheet" : "border-print-line bg-sheet"}`}
    >
      <p className={large ? "display text-xl" : "font-semibold"}>{title}</p>
      {file ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="break-all font-medium">{file.name}</span>
          <span className={`text-sm ${tooLarge ? "font-semibold text-wrong" : "text-ink-soft"}`}>
            {fileSize(file.size)}
            {tooLarge ? `, over the ${maxMb} MB limit` : ""}
          </span>
          <button className="btn btn-small btn-quiet" onClick={() => onChange(null)}>
            Remove
          </button>
        </div>
      ) : (
        <>
          <p className="hint">{help}</p>
          <div>
            <label htmlFor={inputId} className={`btn btn-small ${large ? "btn-primary" : ""}`}>
              Choose a PDF
            </label>
            <span className="hint ml-3 hidden sm:inline">or drop it here</span>
          </div>
        </>
      )}
      {refused && <p className="text-sm font-semibold text-wrong">{refused}</p>}
      <input
        id={inputId}
        type="file"
        accept="application/pdf,.pdf"
        className="sr-only"
        onChange={(event) => {
          take(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
    </div>
  );
}

export default function NewMock() {
  const router = useRouter();
  const { config } = useSession();
  const [exams, setExams] = useState<Exam[] | null>(null);
  const [examName, setExamName] = useState("");
  const [paperId, setPaperId] = useState("");
  const [title, setTitle] = useState("");
  const [provider, setProvider] = useState("");
  const [paper, setPaper] = useState<File | null>(null);
  const [answerKey, setAnswerKey] = useState<File | null>(null);
  const [responseSheet, setResponseSheet] = useState<File | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [requested, setRequested] = useState(false);

  useEffect(() => {
    api.exams().then(
      (loaded) => {
        setExams(loaded);
        const last = readLastPaper();
        const lastExam = loaded.find((exam) => exam.papers.some((p) => p.id === last));
        const exam = lastExam ?? loaded[0];
        if (exam) {
          setExamName(exam.exam_name);
          setPaperId(lastExam ? (last as string) : exam.papers[0].id);
        }
      },
      (e) => setError(errorMessage(e)),
    );
  }, []);

  const papers = useMemo(
    () => exams?.find((exam) => exam.exam_name === examName)?.papers ?? [],
    [exams, examName],
  );
  const selectedPaper = papers.find((p) => p.id === paperId);
  const limit = config.max_file_mb * 1024 * 1024;
  const files = { paper, answer_key: answerKey, response_sheet: responseSheet };
  const oversize = Object.values(files).some((file) => file !== null && file.size > limit);
  const canSubmit = paper !== null && paperId !== "" && !oversize && progress === null;

  async function submit() {
    if (!paper) return;
    setError(null);
    try {
      const kinds = (Object.keys(files) as FileKind[]).filter((kind) => files[kind] !== null);
      setProgress("Preparing the upload…");
      const created = await api.createMock({
        exam_paper_id: paperId,
        title: title.trim(),
        provider_name: provider.trim(),
        files: kinds,
      });
      for (const kind of kinds) {
        setProgress(`Uploading the ${kind.replace("_", " ")}…`);
        await uploadFile(created.uploads[kind], files[kind] as File);
      }
      setProgress("Starting…");
      await api.startMock(created.mock.id);
      rememberPaper(paperId);
      router.push(mockHref(created.mock.id));
    } catch (e) {
      setError(errorMessage(e));
      setProgress(null);
    }
  }

  async function requestExam() {
    const name = window.prompt("Which exam should be added?");
    if (!name || name.trim().length < 2) return;
    try {
      await api.requestExam(name.trim());
      setRequested(true);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const nothingForAnswers = !responseSheet;
  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-8">
      <div className="flex flex-col gap-2">
        <Link href="/" className="btn btn-small btn-quiet -ml-2 self-start">
          Back to your mocks
        </Link>
        <h1 className="display text-4xl">Analyze a mock</h1>
      </div>

      <section className="flex flex-col gap-3">
        <h2 className="display text-xl">Which exam is this mock for?</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="exam">
              Exam
            </label>
            <select
              id="exam"
              className="field"
              value={examName}
              onChange={(event) => {
                setExamName(event.target.value);
                const next = exams?.find((exam) => exam.exam_name === event.target.value);
                setPaperId(next?.papers[0]?.id ?? "");
              }}
            >
              {exams?.map((exam) => (
                <option key={exam.exam_name} value={exam.exam_name}>
                  {exam.exam_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="paper">
              Paper
            </label>
            <select id="paper" className="field" value={paperId} onChange={(event) => setPaperId(event.target.value)}>
              {papers.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.paper_name}
                </option>
              ))}
            </select>
          </div>
        </div>
        <p className="hint">
          {selectedPaper &&
            `Scored as ${selectedPaper.marks_per_question} marks for a right answer and ${selectedPaper.penalty_per_wrong} off for a wrong one. `}
          {requested ? (
            "Your exam request is recorded."
          ) : (
            <button className="font-semibold text-ink underline underline-offset-4" onClick={requestExam}>
              Preparing for another exam? Request it
            </button>
          )}
        </p>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="display text-xl">Upload the paper</h2>
        <DropZone
          large
          title="Mock paper"
          help={`The question paper as a PDF, up to ${config.max_file_mb} MB and ${config.max_pages} pages. English, Hindi or both. If you ticked your answers on it, upload that copy.`}
          file={paper}
          onChange={setPaper}
          maxMb={config.max_file_mb}
        />
        <div className="grid gap-3 sm:grid-cols-2">
          <DropZone
            title="Answer key, if you have it"
            help={
              config.ai_enabled
                ? "Without it, AI works out the answers and marks the ones it is unsure about."
                : "Without it, you set the right answers yourself after the report."
            }
            file={answerKey}
            onChange={setAnswerKey}
            maxMb={config.max_file_mb}
          />
          <DropZone
            title="Response sheet, if you have it"
            help="The record of your answers from the test platform."
            file={responseSheet}
            onChange={setResponseSheet}
            maxMb={config.max_file_mb}
          />
        </div>
        {paper && nothingForAnswers && (
          <p className="hint">
            With no response sheet, tick marks on the paper are read. If there are none, you fill in your answers
            on a bubble sheet.
          </p>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="display text-xl">Name it, so you can find it later</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="title">
              Title
            </label>
            <input
              id="title"
              className="field"
              maxLength={200}
              placeholder="Full test 7"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </div>
          <div>
            <label className="label" htmlFor="provider">
              Test provider
            </label>
            <input
              id="provider"
              className="field"
              maxLength={200}
              value={provider}
              onChange={(event) => setProvider(event.target.value)}
            />
          </div>
        </div>
        <p className="hint">Both are optional.</p>
      </section>

      <ErrorNotice message={error} />

      <ActionBar>
        <p className="hint">
          {progress ?? (paper ? "Next, you check the questions that were read." : "Choose the mock paper to continue.")}
        </p>
        <button className="btn btn-primary" disabled={!canSubmit} onClick={submit}>
          {progress ? "Uploading…" : "Upload and read the paper"}
        </button>
      </ActionBar>
    </div>
  );
}
