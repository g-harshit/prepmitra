"use client";

import { onServerWaking } from "@prepmitra/api-client";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";

// The host puts the API to sleep after 15 minutes without a request.
const PING_EVERY_MS = 4 * 60 * 1000;
// Someone who has not touched the page for this long is taken to have left it.
const ACTIVE_FOR_MS = 10 * 60 * 1000;

/**
 * Keeps the server awake while someone is using the site, wakes it as soon as they
 * come back to an open page, and says so while a request waits for it to start.
 */
export function ServerWake() {
  const [waking, setWaking] = useState(false);
  const [seconds, setSeconds] = useState(0);

  useEffect(() => onServerWaking(setWaking), []);

  useEffect(() => {
    if (!waking) return;
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => {
      clearInterval(timer);
      setSeconds(0);
    };
  }, [waking]);

  useEffect(() => {
    let lastPing = Date.now(); // the page's own first requests count as one
    let lastActive = Date.now();

    function ping() {
      if (Date.now() - lastPing < PING_EVERY_MS) return;
      lastPing = Date.now();
      api.wake().catch(() => {});
    }
    // Coming back to the page after a break: wake the server now, before the
    // next click needs it.
    function active() {
      lastActive = Date.now();
      ping();
    }
    function visible() {
      if (document.visibilityState === "visible") active();
    }
    const timer = setInterval(() => {
      const inUse = document.visibilityState === "visible" && Date.now() - lastActive < ACTIVE_FOR_MS;
      if (inUse) ping();
    }, 30_000);

    document.addEventListener("visibilitychange", visible);
    window.addEventListener("focus", active);
    window.addEventListener("pointerdown", active, { passive: true });
    window.addEventListener("keydown", active, { passive: true });
    window.addEventListener("scroll", active, { passive: true });
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("focus", active);
      window.removeEventListener("pointerdown", active);
      window.removeEventListener("keydown", active);
      window.removeEventListener("scroll", active);
    };
  }, []);

  if (!waking) return null;
  return (
    <div role="status" className="fixed inset-x-0 top-0 z-50 border-b border-unsure bg-unsure-pale text-unsure">
      <p className="mx-auto max-w-3xl px-4 py-2 text-sm">
        <strong className="font-semibold">Starting the server.</strong> It sleeps when nobody is using the site
        and takes up to a minute to start. Nothing you entered is lost, and you do not need to click again.
        {seconds >= 5 ? ` ${seconds} seconds so far.` : ""}
      </p>
      <div className="working-bar rounded-none" />
    </div>
  );
}
