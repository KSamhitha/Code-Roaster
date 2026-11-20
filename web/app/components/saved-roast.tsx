// A saved roast as shown on the share page /r/[id]. Rendered by the server page, and by the
// browser (r/[id]/waking-roast.tsx) when the API was asleep during the server render. No hooks or
// browser APIs here, so it renders in either.

import Link from "next/link";
import { Fragment, type CSSProperties } from "react";

import type { Language, SavedRoast } from "../lib/types";
import { DroppedNote, IssuesList, RoastedFiles, ScoreCard } from "./roast-view";

export function RoastYourOwn() {
  return (
    <Link
      href="/"
      className="rounded-md bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700"
    >
      Roast your own code
    </Link>
  );
}

export function RoastNotFound() {
  return (
    <section className="flex flex-col items-start gap-3 rounded-md border border-neutral-300 p-6 dark:border-neutral-700">
      <h2 className="text-xl font-semibold">This roast has left the kitchen</h2>
      <p className="opacity-80">
        We couldn&apos;t find a roast at this link. It may have been mistyped, or it never existed.
      </p>
      <RoastYourOwn />
    </section>
  );
}

export function SavedRoastView({ roast }: { roast: SavedRoast }) {
  const r = roast.result;
  const isRepo = roast.source_type === "repo";
  return (
    <>
      <section className="flex flex-col gap-4 rounded-md border border-neutral-300 p-4 dark:border-neutral-700">
        <p className="text-sm opacity-70">
          {isRepo && roast.source_ref ? (
            <>
              <a href={roast.source_ref} className="font-mono underline" target="_blank" rel="noreferrer">
                {r.repo ?? roast.source_ref}
              </a>
              {r.branch && <span> ({r.branch})</span>}
            </>
          ) : (
            <span>{languageLabel(roast.language)}</span>
          )}
          {roast.level && <span> · {roast.level} roast</span>}
          <span> · {new Date(roast.created_at).toLocaleDateString("en-GB", { dateStyle: "medium" })}</span>
        </p>
        <ScoreCard score={r.score} categories={r.categories} />
        <p className="whitespace-pre-wrap text-sm leading-relaxed">{r.roast}</p>
        <DroppedNote verification={r.verification} />
      </section>

      {isRepo && roast.files && (
        <RoastedFiles files={roast.files.map((path) => ({ path }))} skippedTotal={r.skipped_total} />
      )}
      <IssuesList issues={r.issues} />

      {!isRepo && roast.code && <CodeWithLineNumbers code={roast.code} />}
      {roast.model && <p className="text-xs opacity-50">Answered by {roast.model}</p>}
    </>
  );
}

const LANGUAGE_LABELS: Record<Language, string> = {
  javascript: "JavaScript",
  typescript: "TypeScript",
  python: "Python",
};

function languageLabel(language: string | null): string {
  if (!language) return "Code";
  return LANGUAGE_LABELS[language as Language] ?? language;
}

// Open by default so readers can match "Line 2" in the issues to the code. Numbers are 1-based,
// one per "\n" (like the linters). They're drawn by CSS (.code-lines in globals.css) and the line
// breaks are real "\n" text, so copying gives back the code exactly: original line breaks, empty
// lines included, and no numbers.
function CodeWithLineNumbers({ code }: { code: string }) {
  const lines = code.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n");
  const gutter = { "--gutter": `${String(lines.length).length}ch` } as CSSProperties;
  return (
    <details open className="rounded-md border border-neutral-300 dark:border-neutral-700">
      <summary className="cursor-pointer px-4 py-3 text-sm font-medium">Code</summary>
      <pre className="overflow-x-auto border-t border-neutral-300 px-4 py-4 font-mono text-xs leading-relaxed dark:border-neutral-700">
        <code className="code-lines" style={gutter}>
          {lines.map((line, i) => (
            <Fragment key={i}>
              {i > 0 && "\n"}
              <span className="line">{line}</span>
            </Fragment>
          ))}
        </code>
      </pre>
    </details>
  );
}
