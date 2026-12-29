import { ApiError, createClient } from "@prepmitra/api-client";

// Requests go to /v1 on the web app's own origin. next.config.ts proxies them to the API.
// The API's own address is used only to wake it when the host has put it to sleep.
export const api = createClient({ wakeUrl: process.env.NEXT_PUBLIC_API_WAKE_URL });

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
