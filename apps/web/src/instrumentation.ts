// Runs once when the website's server starts.
//
// On a host that puts idle services to sleep, the website and the API sleep and
// wake separately. A visitor wakes the website first, and the API would only start
// waking when their page asks it for something. Asking here starts the API at the
// same moment, so the two waits overlap.

const TRY_EVERY_MS = 3000;
const GIVE_UP_AFTER_MS = 180_000;

async function wakeApi(apiUrl: string): Promise<void> {
  const giveUpAt = Date.now() + GIVE_UP_AFTER_MS;
  while (Date.now() < giveUpAt) {
    try {
      const response = await fetch(`${apiUrl}/health`, { signal: AbortSignal.timeout(30_000) });
      if (response.ok) return;
    } catch {
      // Not up yet.
    }
    await new Promise((resolve) => setTimeout(resolve, TRY_EVERY_MS));
  }
}

export function register(): void {
  const apiUrl = process.env.API_URL;
  if (process.env.NEXT_RUNTIME !== "nodejs" || !apiUrl) return;
  // Not awaited: the website must not wait for the API before it serves pages.
  void wakeApi(apiUrl);
}
