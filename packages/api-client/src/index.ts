// Typed client for the PrepMitra API.
//
// `schema.ts` is generated from the API's OpenAPI schema. Run `make api-client`
// after changing an endpoint; a mismatch then shows up as a type error in the web app.

import type { components } from "./schema";

export type { components, paths } from "./schema";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
type SignedIn = Schemas["SignedIn"];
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
export type PracticeSet = Schemas["PracticeSetOut"];
export type PracticeSetSummary = Schemas["PracticeSetSummary"];
export type PracticeItem = Schemas["PracticeItemOut"];
export type BeliefLedger = Schemas["BeliefLedger"];
export type Belief = Schemas["BeliefOut"];
export type BeliefCard = Schemas["BeliefCard"];
export type BeliefCheckResult = Schemas["BeliefCheckOut"];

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

// A hosted API that has gone to sleep answers 502 or 503 until it is awake again.
const WAKING = new Set([502, 503]);
const WAKE_RETRY_MS = 3000;
const WAKE_WAIT_MS = 180_000;

type WakeListener = (waking: boolean) => void;
const wakeListeners = new Set<WakeListener>();
let waitingRequests = 0;

function countWaiting(change: 1 | -1): void {
  const before = waitingRequests > 0;
  waitingRequests += change;
  const after = waitingRequests > 0;
  if (before !== after) wakeListeners.forEach((listener) => listener(after));
}

/**
 * Be told when requests start and stop waiting for a sleeping server, so the page
 * can say why nothing is happening. Returns a function that stops the calls.
 */
export function onServerWaking(listener: WakeListener): () => void {
  wakeListeners.add(listener);
  if (waitingRequests > 0) listener(true);
  return () => {
    wakeListeners.delete(listener);
  };
}

export interface ClientOptions {
  /** Prefix for every request. Leave empty when the web app proxies /v1 to the API. */
  baseUrl?: string;
  /**
   * An address on the API itself, for when requests reach it through the website.
   * The host wakes the website and the API separately, and the API only starts to
   * wake once a request arrives at its own address. Asking it directly, at the same
   * moment as the website, lets the two waits overlap instead of adding up.
   */
  wakeUrl?: string;
  /**
   * Set when baseUrl is another address than the page's own. A cookie from there
   * would be a third-party cookie, which browsers block, so the session token is
   * kept in the browser's storage and sent with every request instead.
   */
  tokenAuth?: boolean;
}

const TOKEN_KEY = "pm_session";

function readToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

function keepToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage is unavailable: the session lasts until the page is closed or reloaded.
  }
}

export function createClient(options: ClientOptions = {}) {
  const baseUrl = options.baseUrl ?? "";
  const tokenAuth = options.tokenAuth ?? false;

  function nudgeApi(): void {
    if (!options.wakeUrl) return;
    // "no-cors": the answer cannot be read and does not need to be. Arriving is enough.
    fetch(options.wakeUrl, { mode: "no-cors", cache: "no-store" }).catch(() => {});
  }

  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = tokenAuth ? readToken() : null;
    if (token) headers.Authorization = `Bearer ${token}`;
    const send = async (target = path, how = method, what = body): Promise<Response | null> => {
      try {
        return await fetch(`${baseUrl}/v1${target}`, {
          method: how,
          credentials: tokenAuth ? "omit" : "include",
          headers: what === undefined ? (token ? { Authorization: headers.Authorization } : undefined) : headers,
          body: what === undefined ? undefined : JSON.stringify(what),
        });
      } catch (error) {
        // From another address, a host that is starting the API answers without
        // the permission headers a browser needs, and the browser reports that as
        // a failed request with no status. Treat it as "not up yet".
        if (tokenAuth) return null;
        throw error;
      }
    };
    const notUp = (answer: Response | null) => answer === null || WAKING.has(answer.status);
    // A 502 or 503 comes from the host while the API wakes, not from the API, so
    // the request was not carried out and is safe to send again. Ask again every
    // few seconds: the API starts answering the moment it is up.
    let response = await send();
    if (notUp(response)) {
      countWaiting(1);
      nudgeApi();
      try {
        const giveUpAt = Date.now() + WAKE_WAIT_MS;
        while (notUp(response) && Date.now() < giveUpAt) {
          await new Promise((resolve) => setTimeout(resolve, WAKE_RETRY_MS));
          if (response === null && method !== "GET") {
            // A failure with no status does not say whether a change went through.
            // Wait with a harmless read until the API answers, then send it once.
            const up = await send("/config", "GET", undefined);
            response = up?.ok ? await send() : up;
          } else {
            response = await send();
          }
        }
      } finally {
        countWaiting(-1);
      }
    }
    if (response === null) {
      throw new ApiError(0, "The server could not be reached. Check your connection and try again.");
    }
    if (response.status === 204) return undefined as T;
    const data: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      throw new ApiError(response.status, messageFrom(data, `Request failed (${response.status})`));
    }
    return data as T;
  }

  function startSession(signedIn: SignedIn): User {
    if (tokenAuth) keepToken(signedIn.token);
    return signedIn;
  }

  return {
    // Sign-in and profile
    config: () => request<PublicConfig>("GET", "/config"),
    /** A cheap request that wakes a sleeping API, or keeps an awake one from sleeping. */
    wake: () => {
      nudgeApi();
      return request<PublicConfig>("GET", "/config");
    },
    me: () => request<User>("GET", "/me"),
    signInWithGoogle: (credential: string) =>
      request<SignedIn>("POST", "/auth/google", { credential }).then(startSession),
    signInForDevelopment: () => request<SignedIn>("POST", "/auth/dev", {}).then(startSession),
    signOut: () => {
      keepToken(null);
      return request<void>("POST", "/auth/logout");
    },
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

    // Practice tests
    createPracticeSet: (input: { mock_id?: string; exam_paper_id?: string; subtopics?: string[]; size?: number }) =>
      request<PracticeSet>("POST", "/practice-sets", input),
    practiceSets: (mockId?: string) =>
      request<PracticeSetSummary[]>("GET", `/practice-sets${mockId ? `?mock_id=${mockId}` : ""}`),
    practiceSet: (id: string) => request<PracticeSet>("GET", `/practice-sets/${id}`),
    savePracticeAnswer: (setId: string, itemId: string, option: OptionKey | null) =>
      request<PracticeSet>("PUT", `/practice-sets/${setId}/answers`, {
        answers: [{ item_id: itemId, chosen_option: option }],
      }),
    finishPracticeSet: (id: string) => request<PracticeSet>("POST", `/practice-sets/${id}/finish`),
    reportPracticeItem: (setId: string, itemId: string, note: string) =>
      request<unknown>("POST", `/practice-sets/${setId}/items/${itemId}/report`, { note }),
    deletePracticeSet: (id: string) => request<void>("DELETE", `/practice-sets/${id}`),

    // Beliefs to fix
    beliefs: (mockId?: string) => request<BeliefLedger>("GET", `/beliefs${mockId ? `?mock_id=${mockId}` : ""}`),
    dueBeliefs: (mockId?: string) =>
      request<BeliefCard[]>("GET", `/beliefs/due?limit=20${mockId ? `&mock_id=${mockId}` : ""}`),
    checkBelief: (id: string, answer: boolean) =>
      request<BeliefCheckResult>("POST", `/beliefs/${id}/check`, { answer }),
    buildBeliefs: (mockId: string) => request<BeliefLedger>("POST", `/mocks/${mockId}/beliefs/build`),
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
