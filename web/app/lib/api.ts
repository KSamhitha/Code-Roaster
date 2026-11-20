import type { SavedRoast } from "./types";

// Browser calls (inlined at build time).
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Server-side calls from the Next.js server (share page, OG image). Can differ from the browser
// URL, e.g. an internal hostname in production.
const SERVER_API_URL = process.env.API_URL ?? API_URL;
// Short on purpose: a sleeping API (Render free plan) takes ~50s to wake, and the share page hands
// that wait to the browser (r/[id]/waking-roast.tsx) instead of blocking the server render.
const SAVED_ROAST_TIMEOUT_MS = 6_000;

export type SavedRoastLookup =
  | { status: "ok"; roast: SavedRoast }
  | { status: "missing" } // unknown or malformed id
  // No answer from our API: network error, timeout, or the host's own 502/503/504 while it wakes.
  | { status: "unreachable"; message: string }
  | { status: "error"; message: string }; // the API answered with an error of its own

// Our API sends {error} (or {detail}, older builds) with every error. A 502/503/504 without one
// comes from the host in front of it, e.g. Render while a sleeping service starts.
function apiErrorMessage(data: unknown): string | null {
  if (typeof data !== "object" || data === null) return null;
  const { error, detail } = data as { error?: unknown; detail?: unknown };
  const message = error ?? detail;
  return typeof message === "string" ? message : null;
}

export const WAKING_MESSAGE =
  "Waking up the server (free hosting sleeps when idle)… this can take up to a minute.";

export function isServerWaking(status: number, data: unknown): boolean {
  return [502, 503, 504].includes(status) && apiErrorMessage(data) === null;
}

export async function fetchSavedRoast(
  baseUrl: string,
  id: string,
  { timeoutMs, signal }: { timeoutMs: number; signal?: AbortSignal },
): Promise<SavedRoastLookup> {
  const timeout = AbortSignal.timeout(timeoutMs);
  try {
    const res = await fetch(`${baseUrl}/roasts/${encodeURIComponent(id)}`, {
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      cache: "no-store",
    });
    if (res.status === 404 || res.status === 400) return { status: "missing" };
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      if (isServerWaking(res.status, data)) {
        return { status: "unreachable", message: `The API returned ${res.status}.` };
      }
      return { status: "error", message: apiErrorMessage(data) ?? `The API returned ${res.status}.` };
    }
    return { status: "ok", roast: (await res.json()) as SavedRoast };
  } catch (e) {
    // A caller's own abort (component unmounted) propagates; everything else is "unreachable".
    if (signal?.aborted) throw e;
    if (timeout.aborted) {
      return { status: "unreachable", message: `The API didn't answer within ${Math.round(timeoutMs / 1000)}s.` };
    }
    return { status: "unreachable", message: "Could not reach the API." };
  }
}

// Server-side lookup for the share page and its OG image.
export function getSavedRoast(id: string, timeoutMs = SAVED_ROAST_TIMEOUT_MS): Promise<SavedRoastLookup> {
  return fetchSavedRoast(SERVER_API_URL, id, { timeoutMs });
}

export function firstSentence(text: string, maxChars = 160): string {
  const clean = text.replace(/\s+/g, " ").trim();
  const match = clean.match(/^.+?[.!?](?=\s|$)/);
  const sentence = match ? match[0] : clean;
  return sentence.length <= maxChars ? sentence : `${sentence.slice(0, maxChars - 1).trimEnd()}…`;
}
