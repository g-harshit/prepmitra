import { ApiError, createClient } from "@prepmitra/api-client";

// On your own computer requests go to /v1 on the web app's own address, and
// next.config.ts passes them to the API. The hosted website is plain files with no
// server to do that, so there the browser calls the API at its own address and
// signs in with a token (see api-client).
const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "";

export const api = createClient({
  baseUrl: apiUrl,
  tokenAuth: apiUrl !== "",
  wakeUrl: process.env.NEXT_PUBLIC_API_WAKE_URL,
});

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong. Try again.";
}

export const OPTION_KEYS = ["a", "b", "c", "d"] as const;

export const STATUS_LABELS: Record<string, string> = {
  created: "Waiting for upload",
  extracting: "Reading the paper",
  questions_ready: "Check the questions",
  capturing_answers: "Finding your answers",
  answers_ready: "Confirm your answers",
  analyzing: "Analyzing",
  report_ready: "Report ready",
  failed: "Failed",
};

export const KEY_SOURCE_LABELS: Record<string, string> = {
  uploaded: "Uploaded answer key",
  paper: "Answer key printed in the paper",
  ai: "AI-generated answer key",
  ai_edited: "AI-generated answer key with your changes",
  manual: "Answer key entered by you",
  none: "No answer key",
};

export const ANSWER_SOURCE_LABELS: Record<string, string> = {
  response_sheet: "Response sheet",
  tick_marks: "Tick marks on the paper",
  manual: "Entered by you",
};

export function formatDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function percent(value: number | null): string {
  return value === null ? "–" : `${Math.round(value * 100)}%`;
}
