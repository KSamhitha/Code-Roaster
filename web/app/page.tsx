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

type RoastResult = {
  roast: string;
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
        const detail = typeof data?.detail === "string" ? data.detail : `Request failed (${res.status}).`;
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
        {result && <div className="whitespace-pre-wrap text-sm leading-relaxed">{result.roast}</div>}
        {!loading && !error && !result && <p className="opacity-50">Your roast will appear here.</p>}
      </section>

      {result && <LinterPanel result={result} />}
    </main>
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
