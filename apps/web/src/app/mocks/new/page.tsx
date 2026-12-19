"use client";

import type { Exam, FileKind } from "@prepmitra/api-client";
import { uploadFile } from "@prepmitra/api-client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { useSession } from "@/components/session";
import { ErrorNotice } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";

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

function FileField({
  label,
  hint,
  required,
  file,
  onChange,
  maxMb,
}: {
  label: string;
  hint: string;
  required?: boolean;
  file: File | null;
  onChange: (file: File | null) => void;
  maxMb: number;
}) {
  const tooLarge = file !== null && file.size > maxMb * 1024 * 1024;
  return (
    <div>
      <label className="label">
        {label} {required ? "" : <span className="font-normal text-muted">(optional)</span>}
      </label>
      <input
        type="file"
        accept="application/pdf,.pdf"
        className="field file:mr-3 file:rounded-md file:border-0 file:bg-brand-soft file:px-3 file:py-1 file:text-sm file:text-brand"
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
      <p className={`mt-1 text-sm ${tooLarge ? "text-bad" : "text-muted"}`}>
        {tooLarge ? `This file is larger than ${maxMb} MB.` : hint}
      </p>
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
      setProgress("Starting the analysis…");
      await api.startMock(created.mock.id);
      rememberPaper(paperId);
      router.push(`/mocks/${created.mock.id}`);
    } catch (e) {
      setError(errorMessage(e));
      setProgress(null);
    }
  }

  async function requestExam() {
    const name = window.prompt("Which exam should we add?");
    if (!name || name.trim().length < 2) return;
    try {
      await api.requestExam(name.trim());
      setRequested(true);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-5">
      <div>
        <h1 className="text-xl font-semibold">Analyze a mock</h1>
        <p className="hint">Choose the exam, then upload the mock paper as a PDF.</p>
      </div>

      <section className="card flex flex-col gap-4">
        <h2 className="font-medium">1. Exam</h2>
        <div className="grid gap-4 sm:grid-cols-2">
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
        {selectedPaper && (
          <p className="hint">
            {selectedPaper.question_count} questions, {selectedPaper.marks_per_question} marks each,{" "}
            {selectedPaper.penalty_per_wrong} deducted for a wrong answer.
          </p>
        )}
        <p className="hint">
          {requested ? (
            "Thanks. Your request is recorded."
          ) : (
            <button className="text-brand underline" onClick={requestExam}>
              Request my exam
            </button>
          )}
        </p>
      </section>

      <section className="card flex flex-col gap-4">
        <h2 className="font-medium">2. Files</h2>
        <FileField
          label="Mock paper"
          hint={`PDF, up to ${config.max_file_mb} MB and ${config.max_pages} pages. English, Hindi or both.`}
          required
          file={paper}
          onChange={setPaper}
          maxMb={config.max_file_mb}
        />
        <FileField
          label="Answer key"
          hint={
            config.ai_enabled
              ? "Without one, AI generates a key and marks the answers it is unsure about."
              : "Without one, you enter the correct answers yourself after the report."
          }
          file={answerKey}
          onChange={setAnswerKey}
          maxMb={config.max_file_mb}
        />
        <FileField
          label="Response sheet"
          hint="Your answers, downloaded from the test platform. Without it, tick marks on the paper are read, or you enter your answers."
          file={responseSheet}
          onChange={setResponseSheet}
          maxMb={config.max_file_mb}
        />
      </section>

      <section className="card flex flex-col gap-4">
        <h2 className="font-medium">3. Name</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="title">
              Title <span className="font-normal text-muted">(optional)</span>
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
              Test provider <span className="font-normal text-muted">(optional)</span>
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
      </section>

      <ErrorNotice message={error} />
      <div className="flex items-center gap-3">
        <button className="btn btn-primary" disabled={!canSubmit} onClick={submit}>
          {progress ?? "Upload and analyze"}
        </button>
        {!paper && <span className="hint">Choose the mock paper to continue.</span>}
      </div>
    </div>
  );
}
