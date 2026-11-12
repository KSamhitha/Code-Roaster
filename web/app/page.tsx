"use client";

import { useState } from "react";

type Language = "javascript" | "typescript" | "python";
type Level = "mild" | "medium" | "savage";

type Finding = {
  tool: string;
  rule: string;
  line: number;
  column: number;
  message: string;
  severity: "error" | "warning";
};

type Source = "linter" | "suspected" | "opinion";

type Issue = {
  source: Source;
  line: number | null;
  rule: string | null;
  title: string;
  explanation: string;
  failing_input: string | null;
  fix: string;
};

type Categories = { bugs: number; readability: number; naming: number; best_practices: number };

type Verification = {
  dropped_invented_linter: number;
  dropped_bad_line: number;
  dropped_missing_input: number;
  score_inconsistent: boolean;
};

type RoastResult = {
  roast: string;
  score: number;
  categories: Categories;
  issues: Issue[];
  verification: Verification;
  findings: Finding[];
  linter_ok: boolean;
  linter: string;
  linter_error: string | null;
  model: string;
  served_by_fallback: boolean;
};

const LINTER_NAMES: Record<string, string> = { eslint: "ESLint", ruff: "Ruff" };

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const MAX_CODE_CHARS = 20_000;
const REQUEST_TIMEOUT_MS = 180_000;

export default function Home() {
  const [code, setCode] = useState("");
  const [language, setLanguage] = useState<Language>("javascript");
  const [level, setLevel] = useState<Level>("medium");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RoastResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const tooLong = code.length > MAX_CODE_CHARS;

  async function handleRoast() {
    setLoading(true);
    setError(null);
    setResult(null);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    try {
      const res = await fetch(`${API_URL}/roast`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, language, level }),
        signal: controller.signal,
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        // Roast/LLM errors come back as {error}, request validation errors as {detail}.
        const message = data?.error ?? data?.detail;
        const detail = typeof message === "string" ? message : `Request failed (${res.status}).`;
        throw new Error(detail);
      }
      setResult(data as RoastResult);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") {
        setError("The roast took too long. Try again.");
      } else if (e instanceof TypeError) {
        setError(`Could not reach the API at ${API_URL}. Is it running?`);
      } else {
        setError(e instanceof Error ? e.message : "Something went wrong.");
      }
    } finally {
      clearTimeout(timer);
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-10 flex flex-col gap-6">
      <header>
        <h1 className="text-3xl font-bold">Code Roaster</h1>
        <p className="text-sm opacity-70">Paste your code. Get roasted. Get better.</p>
      </header>

      <div className="flex flex-col gap-2">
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

      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="language" className="text-sm font-medium">
            Language
          </label>
          <select
            id="language"
            value={language}
            onChange={(e) => setLanguage(e.target.value as Language)}
            className="rounded-md border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2"
          >
            <option value="javascript">JavaScript</option>
            <option value="typescript">TypeScript</option>
            <option value="python">Python</option>
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="level" className="text-sm font-medium">
            Roast level
          </label>
          <select
            id="level"
            value={level}
            onChange={(e) => setLevel(e.target.value as Level)}
            className="rounded-md border border-neutral-300 dark:border-neutral-700 bg-transparent px-3 py-2"
          >
            <option value="mild">Mild</option>
            <option value="medium">Medium</option>
            <option value="savage">Savage</option>
          </select>
        </div>

        <button
          onClick={handleRoast}
          disabled={loading || !code.trim() || tooLong}
          className="rounded-md bg-orange-600 px-5 py-2 font-semibold text-white hover:bg-orange-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? "Roasting…" : "Roast"}
        </button>
      </div>

      <section
        aria-live="polite"
        className="min-h-32 rounded-md border border-neutral-300 dark:border-neutral-700 p-4"
      >
        {loading && <p className="animate-pulse opacity-70">Preheating the oven…</p>}
        {error && <p className="text-red-600">{error}</p>}
        {result && (
          <div className="flex flex-col gap-4">
            <ScoreCard score={result.score} categories={result.categories} />
            <p className="whitespace-pre-wrap text-sm leading-relaxed">{result.roast}</p>
            <DroppedNote verification={result.verification} />
          </div>
        )}
        {!loading && !error && !result && <p className="opacity-50">Your roast will appear here.</p>}
      </section>

      {result && <IssuesList issues={result.issues} />}
      {result && <LinterPanel result={result} />}
    </main>
  );
}

// 0-3 green, 4-6 amber, 7-10 red. Higher is worse.
function crimeColor(value: number) {
  if (value <= 3) return { text: "text-green-700 dark:text-green-400", bar: "bg-green-600" };
  if (value <= 6) return { text: "text-amber-700 dark:text-amber-400", bar: "bg-amber-500" };
  return { text: "text-red-700 dark:text-red-400", bar: "bg-red-600" };
}

const CATEGORY_LABELS: [keyof Categories, string][] = [
  ["bugs", "Bugs"],
  ["readability", "Readability"],
  ["naming", "Naming"],
  ["best_practices", "Best practices"],
];

function ScoreCard({ score, categories }: { score: number; categories: Categories }) {
  return (
    <div className="flex flex-wrap items-center gap-x-8 gap-y-4 rounded-md bg-neutral-100 p-4 dark:bg-neutral-900">
      <div>
        <div className="text-xs font-medium uppercase tracking-wide opacity-60">Code Crimes</div>
        <div className={`text-5xl font-bold tabular-nums ${crimeColor(score).text}`}>
          {score}
          <span className="text-2xl opacity-60">/10</span>
        </div>
        <span className="sr-only">Code Crimes: {score}/10 (0 is spotless, 10 is a crime scene)</span>
      </div>
      <dl className="grid min-w-48 flex-1 grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-1.5 text-xs">
        {CATEGORY_LABELS.map(([key, label]) => {
          const value = categories[key];
          return (
            <div key={key} className="contents">
              <dt className="opacity-70">{label}</dt>
              <dd className="h-2 overflow-hidden rounded-full bg-neutral-300 dark:bg-neutral-700">
                <div className={`h-full rounded-full ${crimeColor(value).bar}`} style={{ width: `${value * 10}%` }} />
              </dd>
              <dd className="tabular-nums opacity-70">{value}</dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}

function DroppedNote({ verification }: { verification: Verification }) {
  const dropped =
    verification.dropped_invented_linter + verification.dropped_bad_line + verification.dropped_missing_input;
  if (dropped === 0) return null;
  return (
    <p className="text-xs text-neutral-500">
      {dropped} unverified {dropped === 1 ? "claim" : "claims"} removed
    </p>
  );
}

const SOURCE_GROUPS: { source: Source; label: string; badge: string }[] = [
  { source: "linter", label: "LINTER", badge: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-200" },
  { source: "suspected", label: "SUSPECTED", badge: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200" },
  {
    source: "opinion",
    label: "OPINION",
    badge: "bg-neutral-200 text-neutral-800 dark:bg-neutral-800 dark:text-neutral-200",
  },
];

function IssuesList({ issues }: { issues: Issue[] }) {
  if (issues.length === 0) return null;
  return (
    <section className="flex flex-col gap-5">
      <h2 className="text-lg font-semibold">Issues</h2>
      {SOURCE_GROUPS.map(({ source, label, badge }) => {
        const group = issues.filter((i) => i.source === source);
        if (group.length === 0) return null;
        return (
          <div key={source} className="flex flex-col gap-3">
            <h3 className="text-xs font-semibold tracking-wide opacity-60">
              {label} ({group.length})
            </h3>
            <ul className="flex flex-col gap-3">
              {group.map((issue, i) => (
                <li key={i} className="rounded-md border border-neutral-300 p-3 text-sm dark:border-neutral-700">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded px-1.5 py-0.5 text-xs font-semibold ${badge}`}>{label}</span>
                    {issue.line !== null && <span className="tabular-nums text-xs opacity-60">Line {issue.line}</span>}
                    {issue.rule && <code className="font-mono text-xs opacity-60">{issue.rule}</code>}
                    <span className="font-medium">{issue.title}</span>
                  </div>
                  <p className="mt-2 leading-relaxed">{issue.explanation}</p>
                  {issue.source === "suspected" && issue.failing_input && (
                    <p className="mt-2">
                      <span className="text-xs font-medium opacity-60">Failing input: </span>
                      <code className="break-words rounded bg-neutral-100 px-1.5 py-0.5 font-mono text-xs dark:bg-neutral-900">
                        {issue.failing_input}
                      </code>
                    </p>
                  )}
                  <p className="mt-2">
                    <span className="text-xs font-medium opacity-60">Fix: </span>
                    {issue.fix}
                  </p>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </section>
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
        )}
        <p className="mt-3 text-xs opacity-50">
          Answered by {result.model}
          {result.served_by_fallback ? " (fallback model)" : ""}
        </p>
      </div>
    </details>
  );
}
