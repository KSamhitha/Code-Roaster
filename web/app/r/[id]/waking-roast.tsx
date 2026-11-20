"use client";

import { useEffect, useState } from "react";

import { RoastNotFound, SavedRoastView } from "../../components/saved-roast";
import { API_URL, fetchSavedRoast, WAKING_MESSAGE } from "../../lib/api";
import type { SavedRoast } from "../../lib/types";

// The server render couldn't reach the API, most likely because the free host put it to sleep
// (~50s to wake). Keep asking from the browser instead of showing an error straight away.
const RETRY_EVERY_MS = 5_000;
const GIVE_UP_AFTER_MS = 90_000;
// The host may hold a request open while the API starts, so one attempt can take a while.
const ATTEMPT_TIMEOUT_MS = 20_000;

type State =
  | { kind: "waking" }
  | { kind: "ok"; roast: SavedRoast }
  | { kind: "missing" }
  | { kind: "error"; message: string };

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(signal.reason);
      },
      { once: true },
    );
  });
}

export function WakingRoast({ id }: { id: string }) {
  const [state, setState] = useState<State>({ kind: "waking" });

  useEffect(() => {
    const controller = new AbortController();
    const deadline = Date.now() + GIVE_UP_AFTER_MS;

    async function poll() {
      for (;;) {
        const timeoutMs = Math.max(1_000, Math.min(ATTEMPT_TIMEOUT_MS, deadline - Date.now()));
        const lookup = await fetchSavedRoast(API_URL, id, { timeoutMs, signal: controller.signal });
        if (lookup.status === "ok") return setState({ kind: "ok", roast: lookup.roast });
        if (lookup.status === "missing") return setState({ kind: "missing" });
        // An error from the API itself won't fix itself by waiting: show it now.
        if (lookup.status === "error") return setState({ kind: "error", message: lookup.message });
        if (Date.now() + RETRY_EVERY_MS >= deadline) return setState({ kind: "error", message: lookup.message });
        await sleep(RETRY_EVERY_MS, controller.signal);
      }
    }

    // Rejects only when aborted (unmount), which needs no handling.
    poll().catch(() => {});
    return () => controller.abort();
  }, [id]);

  switch (state.kind) {
    case "ok":
      return <SavedRoastView roast={state.roast} />;
    case "missing":
      return <RoastNotFound />;
    case "error":
      return (
        <div className="flex flex-col items-start gap-3">
          <p className="text-red-600">
            Couldn&apos;t load this roast right now: {state.message} Try again in a moment.
          </p>
          <button
            onClick={() => window.location.reload()}
            className="rounded-md border border-neutral-300 px-4 py-2 text-sm font-medium hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-900"
          >
            Try again
          </button>
        </div>
      );
    case "waking":
      return (
        <p role="status" className="animate-pulse opacity-70">
          {WAKING_MESSAGE}
        </p>
      );
  }
}
