// Typed client for the PrepMitra API.
//
// `schema.ts` is generated from the API's OpenAPI schema. Run `make api-client`
// after changing an endpoint; a mismatch then shows up as a type error in the web app.

import type { components } from "./schema";

export type { components, paths } from "./schema";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
export type PublicConfig = Schemas["PublicConfig"];
export type Exam = Schemas["ExamOut"];
export type Paper = Schemas["PaperOut"];
export type Mock = Schemas["MockOut"];
export type MockCreated = Schemas["MockCreated"];
export type UploadTarget = Schemas["UploadTarget"];
export type Question = Schemas["QuestionOut"];
export type QuestionUpdate = Schemas["QuestionUpdate"];
export type ResponseIn = Schemas["ResponseIn"];
export type Explanation = Schemas["ExplanationOut"];
export type PracticeQuestion = Schemas["PracticeQuestionOut"];
export type PracticeAttemptResult = Schemas["PracticeAttemptOut"];

export type OptionKey = "a" | "b" | "c" | "d";
export type FileKind = "paper" | "answer_key" | "response_sheet";
export type ExplanationLanguage = "english" | "hinglish";

// The report and trends endpoints return free-form JSON, typed here by hand.
export interface Tally {
  total: number;
  attempted: number;
  correct: number;
  wrong: number;
  skipped: number;
  ungraded: number;
  marks_gained: number;
  marks_lost: number;
  score: number;
  max_score: number;
  accuracy: number | null;
  small_sample: boolean;
}

export interface GroupRow extends Tally {
  name: string;
}

export interface Report {
  mock_id: string;
  key_source: string;
  answers_source: string;
  notes: string[];
  marking: { marks_per_question: number; penalty_per_wrong: number };
  summary: Tally;
  excluded: number;
  flagged_key_answers: number;
  tagged: boolean;
  /** Questions that have no topic yet. */
  untagged: number;
  by_topic: GroupRow[];
  by_subtopic: GroupRow[];
  by_question_type: GroupRow[];
  weakest: GroupRow[];
  strongest: GroupRow[];
  guesses: { guesses: number; correct: number; wrong: number; net_marks: number };
}

export interface TrendPoint {
  mock_id: string;
  title: string;
  date: string;
  score: number;
  max_score: number;
  accuracy: number | null;
  attempted: number;
}

export interface TrendSeries {
  name: string;
  points: { mock_id: string; title: string; accuracy: number | null; marks_lost: number; total: number }[];
}

export interface Trends {
  mocks: TrendPoint[];
  by_topic: TrendSeries[];
  by_question_type: TrendSeries[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function messageFrom(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      if (first?.msg) return first.msg;
    }
  }
  return fallback;
}

const WAKING = new Set([502, 503]);
const WAKE_RETRIES = 12;
const WAKE_RETRY_MS = 8000;

export interface ClientOptions {
  /** Prefix for every request. Leave empty when the web app proxies /v1 to the API. */
  baseUrl?: string;
}

export function createClient(options: ClientOptions = {}) {
  const baseUrl = options.baseUrl ?? "";

  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const send = () =>
      fetch(`${baseUrl}/v1${path}`, {
        method,
        credentials: "include",
        headers: body === undefined ? undefined : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    // A hosted API that has gone to sleep answers 502 or 503 until it is awake
    // again, which can take over a minute. Those answers come from the host, not
    // from the API, so the request was not carried out and is safe to send again.
    let response = await send();
    for (let attempt = 0; attempt < WAKE_RETRIES && WAKING.has(response.status); attempt++) {
      await new Promise((resolve) => setTimeout(resolve, WAKE_RETRY_MS));
      response = await send();
    }
    if (response.status === 204) return undefined as T;
    const data: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      throw new ApiError(response.status, messageFrom(data, `Request failed (${response.status})`));
    }
    return data as T;
  }

  return {
    // Sign-in and profile
    config: () => request<PublicConfig>("GET", "/config"),
    me: () => request<User>("GET", "/me"),
    signInWithGoogle: (credential: string) => request<User>("POST", "/auth/google", { credential }),
    signInForDevelopment: () => request<User>("POST", "/auth/dev", {}),
    signOut: () => request<void>("POST", "/auth/logout"),
    setExplanationLanguage: (language: ExplanationLanguage) =>
      request<User>("PATCH", "/me", { explanation_language: language }),

    // Exams
    exams: () => request<Exam[]>("GET", "/exams"),
    requestExam: (examName: string) => request<unknown>("POST", "/exam-requests", { exam_name: examName }),

    // Mocks
    mocks: () => request<Mock[]>("GET", "/mocks"),
    mock: (id: string) => request<Mock>("GET", `/mocks/${id}`),
    createMock: (input: { exam_paper_id: string; title: string; provider_name: string; files: FileKind[] }) =>
      request<MockCreated>("POST", "/mocks", input),
    startMock: (id: string) => request<Mock>("POST", `/mocks/${id}/start`),
    deleteMock: (id: string) => request<void>("DELETE", `/mocks/${id}`),

    // Question check
    questions: (mockId: string) => request<Question[]>("GET", `/mocks/${mockId}/questions`),
    updateQuestion: (mockId: string, questionId: string, changes: QuestionUpdate) =>
      request<Question>("PATCH", `/mocks/${mockId}/questions/${questionId}`, changes),
    confirmQuestions: (mockId: string) => request<Mock>("POST", `/mocks/${mockId}/questions/confirm`),

    // Answer grid
    saveResponses: (mockId: string, responses: ResponseIn[]) =>
      request<Mock>("PUT", `/mocks/${mockId}/responses`, { responses }),
    rereadResponses: (mockId: string) => request<Mock>("POST", `/mocks/${mockId}/responses/reread`),
    confirmResponses: (mockId: string, skipUndetected: boolean) =>
      request<Mock>("POST", `/mocks/${mockId}/responses/confirm`, { skip_undetected: skipUndetected }),

    // Key, report, trends
    runAnalysis: (mockId: string) => request<Mock>("POST", `/mocks/${mockId}/analysis/run`),
    setKey: (mockId: string, questionId: string, option: OptionKey | null) =>
      request<Question>("PATCH", `/mocks/${mockId}/key/${questionId}`, { correct_option: option }),
    report: (mockId: string) => request<Report>("GET", `/mocks/${mockId}/report`),
    trends: () => request<Trends>("GET", "/trends"),

    // Learning
    explanation: (questionId: string) => request<Explanation>("GET", `/questions/${questionId}/explanation`),
    practice: (questionId: string) => request<PracticeQuestion[]>("POST", `/questions/${questionId}/practice`),
    attemptPractice: (practiceId: string, option: OptionKey) =>
      request<PracticeAttemptResult>("POST", `/practice/${practiceId}/attempts`, { chosen_option: option }),
    sendFeedback: (questionId: string, kind: string, note: string) =>
      request<unknown>("POST", "/feedback", { question_id: questionId, kind, note }),
  };
}

export type ApiClient = ReturnType<typeof createClient>;

/** Send a file to the signed upload URL returned when a mock is created. */
export async function uploadFile(target: UploadTarget, file: Blob): Promise<void> {
  const response = await fetch(target.url, { method: target.method, headers: target.headers, body: file });
  if (!response.ok) {
    throw new ApiError(response.status, `The upload failed (${response.status}). Try again.`);
  }
}
