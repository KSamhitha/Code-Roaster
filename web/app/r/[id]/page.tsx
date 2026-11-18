import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { DroppedNote, IssuesList, RoastedFiles, ScoreCard } from "../../components/roast-view";
import { getSavedRoast } from "../../lib/api";
import type { Language } from "../../lib/types";

export const metadata: Metadata = {
  title: "A Code Roaster roast",
  description: "Code Crimes score, roast and real fixes, grounded in static analysis.",
};

// The fetch depends on the id and isn't cached, so it streams inside <Suspense> (Cache Components).
// opengraph-image.tsx in this folder adds the og:image tags automatically.
export default function SharedRoastPage({ params }: PageProps<"/r/[id]">) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-10">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h1 className="text-3xl font-bold">Code Roaster</h1>
          <p className="text-sm opacity-70">A shared roast. Read-only.</p>
        </div>
        <RoastYourOwn />
      </header>
      <Suspense fallback={<p className="animate-pulse opacity-70">Reheating this roast…</p>}>
        <SharedRoast params={params} />
      </Suspense>
    </main>
  );
}

function RoastYourOwn() {
  return (
    <Link
      href="/"
      className="rounded-md bg-orange-600 px-4 py-2 text-sm font-semibold text-white hover:bg-orange-700"
    >
      Roast your own code
    </Link>
  );
}

async function SharedRoast({ params }: { params: PageProps<"/r/[id]">["params"] }) {
  const { id } = await params;
  const lookup = await getSavedRoast(id);

  if (lookup.status === "missing") {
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
  if (lookup.status === "error") {
    return (
      <p className="text-red-600">
        Couldn&apos;t load this roast right now: {lookup.message} Try again in a moment.
      </p>
    );
  }

  const { roast } = lookup;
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
// one per "\n" (like the linters), and not selectable so copying grabs only the code.
function CodeWithLineNumbers({ code }: { code: string }) {
  const lines = code.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n");
  const gutterWidth = `${String(lines.length).length}ch`;
  return (
    <details open className="rounded-md border border-neutral-300 dark:border-neutral-700">
      <summary className="cursor-pointer px-4 py-3 text-sm font-medium">Code</summary>
      <pre className="overflow-x-auto border-t border-neutral-300 py-4 font-mono text-xs leading-relaxed dark:border-neutral-700">
        <code className="block min-w-max">
          {lines.map((line, i) => (
            <span key={i} className="flex px-4">
              <span
                aria-hidden="true"
                style={{ width: gutterWidth }}
                className="mr-4 shrink-0 select-none text-right opacity-40"
              >
                {i + 1}
              </span>
              <span className="whitespace-pre">{line || " "}</span>
            </span>
          ))}
        </code>
      </pre>
    </details>
  );
}
