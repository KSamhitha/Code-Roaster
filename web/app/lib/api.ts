import type { SavedRoast } from "./types";

// Browser calls (inlined at build time).
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Server-side calls from the Next.js server (share page, OG image). Can differ from the browser
// URL, e.g. an internal hostname in production.
const SERVER_API_URL = process.env.API_URL ?? API_URL;
const SAVED_ROAST_TIMEOUT_MS = 10_000;

export type SavedRoastLookup =
  | { status: "ok"; roast: SavedRoast }
  | { status: "missing" } // unknown or malformed id
  | { status: "error"; message: string };

export async function getSavedRoast(id: string): Promise<SavedRoastLookup> {
  try {
    const res = await fetch(`${SERVER_API_URL}/roasts/${encodeURIComponent(id)}`, {
      signal: AbortSignal.timeout(SAVED_ROAST_TIMEOUT_MS),
    });
    if (res.status === 404 || res.status === 400) return { status: "missing" };
    if (!res.ok) {
      const data = await res.json().catch(() => null);
      // The API returns {error}; {detail} is kept for older API builds.
      const message = data?.error ?? data?.detail;
      return {
        status: "error",
        message: typeof message === "string" ? message : `The API returned ${res.status}.`,
      };
    }
    return { status: "ok", roast: (await res.json()) as SavedRoast };
  } catch {
    return { status: "error", message: "Could not reach the API." };
  }
}

export function firstSentence(text: string, maxChars = 160): string {
  const clean = text.replace(/\s+/g, " ").trim();
  const match = clean.match(/^.+?[.!?](?=\s|$)/);
  const sentence = match ? match[0] : clean;
  return sentence.length <= maxChars ? sentence : `${sentence.slice(0, maxChars - 1).trimEnd()}…`;
}
