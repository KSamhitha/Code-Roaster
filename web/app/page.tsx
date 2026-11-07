"use client";

import { useState } from "react";

type Language = "javascript" | "typescript" | "python";
type Level = "mild" | "medium" | "savage";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const MAX_CODE_CHARS = 20_000;
const REQUEST_TIMEOUT_MS = 180_000;

export default function Home() {
  const [code, setCode] = useState("");
  const [language, setLanguage] = useState<Language>("javascript");
  const [level, setLevel] = useState<Level>("medium");
  const [loading, setLoading] = useState(false);
  const [roast, setRoast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const tooLong = code.length > MAX_CODE_CHARS;

  async function handleRoast() {
    setLoading(true);
    setError(null);
    setRoast(null);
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
      setRoast(data.roast);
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
        {roast && <div className="whitespace-pre-wrap text-sm leading-relaxed">{roast}</div>}
        {!loading && !error && !roast && <p className="opacity-50">Your roast will appear here.</p>}
      </section>
    </main>
  );
}
