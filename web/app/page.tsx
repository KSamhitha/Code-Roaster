"use client";

import { useState } from "react";

import { DroppedNote, IssuesList, RoastedFiles, ScoreCard } from "./components/roast-view";
import { API_URL, isServerWaking, WAKING_MESSAGE } from "./lib/api";
import { shareUrl } from "./lib/site";
import type { Language, Level, RepoRoastResult, RoastResult } from "./lib/types";

const LINTER_NAMES: Record<string, string> = { eslint: "ESLint", ruff: "Ruff" };

const MAX_CODE_CHARS = 20_000;
const PASTE_TIMEOUT_MS = 180_000;
// GitHub fetches + up to 8 linter runs + one bigger LLM call.
const REPO_TIMEOUT_MS = 240_000;
// Free hosting (Render) puts the API to sleep when idle; it takes ~50s to wake. While waking, the
// roast request fails, so poll /health and then send the roast once more.
const WAKE_POLL_EVERY_MS = 5_000;
const WAKE_GIVE_UP_AFTER_MS = 90_000;
const HEALTH_TIMEOUT_MS = 20_000;
// Mirrors the API's URL shape (api/app/github.py _REPO_URL) to enable the button and show the
// hint; the API still does the full validation.
const REPO_URL = /^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(\/tree\/[A-Za-z0-9_./-]+?)?\/?$/;
const MAX_REPO_URL_CHARS = 300;
const REPO_URL_HINT = "Enter a public GitHub repo URL like https://github.com/owner/repo";

function isRepoUrl(value: string): boolean {
  const url = value.trim();
  return url.length <= MAX_REPO_URL_CHARS && REPO_URL.test(url);
}

// The API didn't answer: a network error (the host's own 502 page has no CORS headers, so it
// surfaces as one too) or a 502/503/504 that isn't from our API.
class ServerAsleep extends Error {}

async function postRoast(path: string, body: object, timeoutMs: number): Promise<unknown> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    let res: Response;
    try {
      res = await fetch(`${API_URL}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch (e) {
      throw e instanceof TypeError ? new ServerAsleep() : e;
    }
    const data = await res.json().catch(() => null);
    if (isServerWaking(res.status, data)) throw new ServerAsleep();
    if (!res.ok) {
      // The API returns {error} for every failure; {detail} is kept for older API builds.
      const message = data?.error ?? data?.detail;
      throw new Error(typeof message === "string" ? message : `Request failed (${res.status}).`);
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

// True once GET /health answers, false if it still hasn't after WAKE_GIVE_UP_AFTER_MS.
async function waitForApi(): Promise<boolean> {
  const deadline = Date.now() + WAKE_GIVE_UP_AFTER_MS;
  for (;;) {
    const timeoutMs = Math.max(1_000, Math.min(HEALTH_TIMEOUT_MS, deadline - Date.now()));
    try {
      const res = await fetch(`${API_URL}/health`, { signal: AbortSignal.timeout(timeoutMs), cache: "no-store" });
      if (res.ok) return true;
    } catch {
      // Still asleep (or unreachable): try again below.
    }
    if (Date.now() + WAKE_POLL_EVERY_MS >= deadline) return false;
    await new Promise((resolve) => setTimeout(resolve, WAKE_POLL_EVERY_MS));
  }
}

type Tab = "paste" | "repo";
type Outcome = { kind: "paste"; data: RoastResult } | { kind: "repo"; data: RepoRoastResult };

const inputClass = "rounded-md border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2";

export default function Home() {
  const [tab, setTab] = useState<Tab>("paste");
  const [code, setCode] = useState("");
  const [language, setLanguage] = useState<Language>("javascript");
  const [repoUrl, setRepoUrl] = useState("");
  const [level, setLevel] = useState<Level>("medium");
  const [share, setShare] = useState(false);
  const [loading, setLoading] = useState(false);
  const [waking, setWaking] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [error, setError] = useState<string | null>(null);

  const tooLong = code.length > MAX_CODE_CHARS;
  const repoUrlValid = isRepoUrl(repoUrl);
  const showRepoHint = repoUrl.trim() !== "" && !repoUrlValid;
  const canRoast = !loading && (tab === "paste" ? code.trim() !== "" && !tooLong : repoUrlValid);

  async function handleRoast() {
    setLoading(true);
    setError(null);
    setOutcome(null);
    const isRepo = tab === "repo";
    const path = isRepo ? "/roast-repo" : "/roast";
    const timeoutMs = isRepo ? REPO_TIMEOUT_MS : PASTE_TIMEOUT_MS;
    const body = isRepo ? { repo_url: repoUrl.trim(), level, save: share } : { code, language, level, save: share };
    try {
      let data;
      try {
        data = await postRoast(path, body, timeoutMs);
      } catch (e) {
        if (!(e instanceof ServerAsleep)) throw e;
        setWaking(true);
        if (!(await waitForApi())) throw e;
        setWaking(false);
        data = await postRoast(path, body, timeoutMs); // the one automatic retry
      }
      setOutcome(isRepo ? { kind: "repo", data: data as RepoRoastResult } : { kind: "paste", data: data as RoastResult });
    } catch (e) {
      if (e instanceof ServerAsleep) {
        setError(
          `Couldn't reach the server at ${API_URL}. It may still be waking up (free hosting sleeps when idle): try again in a minute.`,
        );
      } else if (e instanceof DOMException && e.name === "AbortError") {
        setError("The roast took too long. Try again.");
      } else {
        setError(e instanceof Error ? e.message : "Something went wrong.");
      }
    } finally {
      setWaking(false);
      setLoading(false);
    }
  }

  const result = outcome?.data;

  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-10 flex flex-col gap-6">
      <header>
        <h1 className="text-3xl font-bold">Code Roaster</h1>
        <p className="text-sm opacity-70">Paste your code or a GitHub repo. Get roasted. Get better.</p>
      </header>

      <div role="tablist" aria-label="What to roast" className="flex gap-1 border-b border-neutral-300 dark:border-neutral-700">
        {(
          [
            ["paste", "Paste code"],
            ["repo", "GitHub repo"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            role="tab"
            id={`tab-${value}`}
            aria-selected={tab === value}
            aria-controls={`panel-${value}`}
            onClick={() => setTab(value)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              tab === value ? "border-orange-600" : "border-transparent opacity-60 hover:opacity-100"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "paste" ? (
        <div id="panel-paste" role="tabpanel" aria-labelledby="tab-paste" className="flex flex-col gap-2">
          <label htmlFor="code" className="text-sm font-medium">
            Code
          </label>
          <textarea
            id="code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="function add(a, b) { return a + b }"
            spellCheck={false}
            className="h-72 w-full rounded-md border border-neutral-300 dark:border-neutral-700 bg-transparent p-3 font-mono text-sm"
          />
          <span className={`text-xs ${tooLong ? "text-red-600" : "opacity-60"}`}>
            {code.length.toLocaleString()} / {MAX_CODE_CHARS.toLocaleString()} characters
          </span>
        </div>
      ) : (
        <div id="panel-repo" role="tabpanel" aria-labelledby="tab-repo" className="flex flex-col gap-2">
          <label htmlFor="repo-url" className="text-sm font-medium">
            Public GitHub repo URL
          </label>
          <input
            id="repo-url"
            type="url"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && canRoast && handleRoast()}
            placeholder="https://github.com/owner/repo"
            spellCheck={false}
            aria-invalid={showRepoHint}
            aria-describedby={showRepoHint ? "repo-url-hint" : undefined}
            className={`${inputClass} font-mono text-sm`}
          />
          {showRepoHint && (
            <span id="repo-url-hint" className="text-xs text-red-600">
              {REPO_URL_HINT}
            </span>
          )}
          <span className="text-xs opacity-60">
            Up to 8 JS, TS or Python files (40 KB total). Tests, dependencies and build output are skipped.
          </span>
        </div>
      )}

      <div className="flex flex-wrap items-end gap-4">
        {tab === "paste" && (
          <div className="flex flex-col gap-1">
            <label htmlFor="language" className="text-sm font-medium">
              Language
            </label>
            <select
              id="language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as Language)}
              className={inputClass}
            >
              <option value="javascript">JavaScript</option>
              <option value="typescript">TypeScript</option>
              <option value="python">Python</option>
            </select>
          </div>
        )}

        <div className="flex flex-col gap-1">
          <label htmlFor="level" className="text-sm font-medium">
            Roast level
          </label>
          <select id="level" value={level} onChange={(e) => setLevel(e.target.value as Level)} className={inputClass}>
            <option value="mild">Mild</option>
            <option value="medium">Medium</option>
            <option value="savage">Savage</option>
          </select>
        </div>

        <button
          onClick={handleRoast}
          disabled={!canRoast}
          className="rounded-md bg-orange-600 px-5 py-2 font-semibold text-white hover:bg-orange-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? "Roasting…" : "Roast"}
        </button>
      </div>

      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={share}
          onChange={(e) => setShare(e.target.checked)}
          className="mt-0.5 h-4 w-4 accent-orange-600"
        />
        <span>Create a share link (anyone with the link can see this roast and code)</span>
      </label>

      <section
        aria-live="polite"
        className="min-h-32 rounded-md border border-neutral-300 dark:border-neutral-700 p-4"
      >
        {loading && (
          <p className="animate-pulse opacity-70">
            {waking ? WAKING_MESSAGE : tab === "repo" ? "Cloning the evidence…" : "Preheating the oven…"}
          </p>
        )}
        {error && <p className="text-red-600">{error}</p>}
        {result && (
          <div className="flex flex-col gap-4">
            {outcome.kind === "repo" && (
              <p className="text-sm">
                <a href={outcome.data.repo_url} className="font-mono underline" target="_blank" rel="noreferrer">
                  {outcome.data.repo}
                </a>
                <span className="opacity-60"> ({outcome.data.branch})</span>
              </p>
            )}
            <ScoreCard score={result.score} categories={result.categories} />
            <p className="whitespace-pre-wrap text-sm leading-relaxed">{result.roast}</p>
            <DroppedNote verification={result.verification} />
          </div>
        )}
        {!loading && !error && !result && <p className="opacity-50">Your roast will appear here.</p>}
      </section>

      {result && (result.id || result.save_error) && <ShareLink id={result.id} error={result.save_error} />}
      {outcome?.kind === "repo" && (
        <RoastedFiles
          files={outcome.data.files.map((f) => ({ path: f.path, lines: f.facts.line_count }))}
          skipped={outcome.data.skipped}
          skippedTotal={outcome.data.skipped_total}
        />
      )}
      {result && <IssuesList issues={result.issues} />}
      {outcome?.kind === "paste" && <LinterPanel result={outcome.data} />}
      {outcome?.kind === "repo" && <RepoLinterPanel result={outcome.data} />}
    </main>
  );
}

function ShareLink({ id, error }: { id: string | null; error: string | null }) {
  const [copied, setCopied] = useState(false);
  if (!id) {
    return <p className="text-sm text-amber-700 dark:text-amber-400">{error ?? "The share link could not be created."}</p>;
  }
  const url = shareUrl(id);

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor="share-url" className="text-sm font-medium">
        Share link
      </label>
      <div className="flex gap-2">
        <input
          id="share-url"
          readOnly
          value={url}
          onFocus={(e) => e.target.select()}
          className={`${inputClass} min-w-0 flex-1 font-mono text-sm`}
        />
        <button
          onClick={copy}
          className="rounded-md border border-neutral-300 px-4 py-2 text-sm font-medium hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-900"
        >
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
    </div>
  );
}

function LinterPanel({ result }: { result: RoastResult }) {
  const tool = LINTER_NAMES[result.linter] ?? result.linter;
  const findings = [...result.findings].sort((a, b) => a.line - b.line || a.column - b.column);
  const summary = result.linter_ok
    ? `${findings.length} ${findings.length === 1 ? "finding" : "findings"}`
    : "unavailable";

  return (
    <details className="rounded-md border border-neutral-300 dark:border-neutral-700">
      <summary className="flex cursor-pointer items-center gap-2 px-4 py-3 text-sm font-medium">
        What the linter found
        <span className="opacity-60">
          ({tool}: {summary})
        </span>
        {!result.linter_ok && (
          <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-900/40 dark:text-amber-200">
            ⚠ Linter unavailable
          </span>
        )}
      </summary>
      <div className="border-t border-neutral-300 px-4 py-3 text-sm dark:border-neutral-700">
        {!result.linter_ok ? (
          <p className="text-amber-800 dark:text-amber-300">
            {tool} could not run for this request{result.linter_error ? `: ${result.linter_error}` : "."} The roast
            above has no linter-confirmed bugs, so treat anything it calls a bug as suspected.
          </p>
        ) : findings.length === 0 ? (
          <p className="opacity-70">{tool} found no issues.</p>
        ) : (
          <FindingList findings={findings} />
        )}
        <p className="mt-3 text-xs opacity-50">
          Answered by {result.model}
          {result.served_by_fallback ? " (fallback model)" : ""}
        </p>
      </div>
    </details>
  );
}

function RepoLinterPanel({ result }: { result: RepoRoastResult }) {
  const total = result.files.reduce((n, f) => n + f.findings.length, 0);
  const down = result.files.filter((f) => !f.linter_ok).length;
  return (
    <details className="rounded-md border border-neutral-300 dark:border-neutral-700">
      <summary className="flex cursor-pointer items-center gap-2 px-4 py-3 text-sm font-medium">
        What the linters found
        <span className="opacity-60">
          ({total} {total === 1 ? "finding" : "findings"} in {result.files.length} files)
        </span>
        {down > 0 && (
          <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-900/40 dark:text-amber-200">
            ⚠ Linter unavailable for {down} {down === 1 ? "file" : "files"}
          </span>
        )}
      </summary>
      <div className="flex flex-col gap-4 border-t border-neutral-300 px-4 py-3 text-sm dark:border-neutral-700">
        {result.files.map((f) => {
          const tool = LINTER_NAMES[f.linter] ?? f.linter;
          const findings = [...f.findings].sort((a, b) => a.line - b.line || a.column - b.column);
          return (
            <div key={f.path} className="flex flex-col gap-1">
              <code className="break-all font-mono text-xs font-semibold">{f.path}</code>
              {!f.linter_ok ? (
                <p className="text-amber-800 dark:text-amber-300">
                  {tool} could not run{f.linter_error ? `: ${f.linter_error}` : "."}
                </p>
              ) : findings.length === 0 ? (
                <p className="opacity-70">{tool} found no issues.</p>
              ) : (
                <FindingList findings={findings} />
              )}
            </div>
          );
        })}
        <p className="text-xs opacity-50">
          Answered by {result.model}
          {result.served_by_fallback ? " (fallback model)" : ""}
        </p>
      </div>
    </details>
  );
}

function FindingList({ findings }: { findings: RoastResult["findings"] }) {
  return (
    <ul className="flex flex-col gap-2">
      {findings.map((f, i) => (
        // Separators are real text (not just CSS gaps) so the line reads and copies as
        // "Line 2:3 · no-var · Unexpected var, ..." regardless of styling.
        <li key={i} className="leading-relaxed">
          <span className="whitespace-nowrap tabular-nums opacity-70">
            Line {f.line}:{f.column}
          </span>
          <span className="opacity-40"> · </span>
          <code
            className={`rounded px-1.5 py-0.5 font-mono text-xs ${
              f.severity === "error"
                ? "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200"
                : "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200"
            }`}
          >
            {f.rule}
          </code>
          <span className="opacity-40"> · </span>
          <span>{f.message}</span>
        </li>
      ))}
    </ul>
  );
}
