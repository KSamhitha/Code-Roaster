// Presentational pieces shared by the home page (client) and the share page /r/[id] (server).
// No hooks or browser APIs here, so they render in either.

import type { Categories, Issue, Source, Verification } from "../lib/types";

// 0-3 green, 4-6 amber, 7-10 red. Higher is worse.
export function crimeColor(value: number) {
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

export function ScoreCard({ score, categories }: { score: number; categories: Categories }) {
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

export function DroppedNote({ verification }: { verification: Verification }) {
  const dropped =
    verification.dropped_invented_linter +
    verification.dropped_bad_line +
    verification.dropped_missing_input +
    (verification.dropped_bad_file ?? 0);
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

export function IssuesList({ issues }: { issues: Issue[] }) {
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
                    {issue.file && <code className="break-all font-mono text-xs opacity-80">{issue.file}</code>}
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

const SKIP_LABELS: Record<string, string> = {
  unsupported_type: "not JS/TS/Python",
  excluded_dir: "dependencies or build output",
  test: "tests",
  minified: "minified",
  too_large: "over 15 KB",
  over_file_limit: "over the 8-file limit",
  over_size_limit: "over the 40 KB total",
  unsafe_path: "unusual file names",
  empty: "empty",
  not_text: "not text",
};

export function RoastedFiles({
  files,
  skipped,
  skippedTotal,
}: {
  files: { path: string; lines?: number }[];
  skipped?: Record<string, number>;
  skippedTotal?: number;
}) {
  const reasons = Object.entries(skipped ?? {})
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1]);
  return (
    <section className="flex flex-col gap-2 text-sm">
      <h2 className="text-lg font-semibold">
        Files roasted ({files.length})
      </h2>
      <ul className="flex flex-col gap-1">
        {files.map((f) => (
          <li key={f.path} className="flex items-baseline gap-2">
            <code className="break-all font-mono text-xs">{f.path}</code>
            {f.lines !== undefined && <span className="text-xs opacity-60">{f.lines} lines</span>}
          </li>
        ))}
      </ul>
      {skippedTotal !== undefined && skippedTotal > 0 && (
        <p className="text-xs opacity-70">
          {skippedTotal.toLocaleString()} {skippedTotal === 1 ? "file" : "files"} skipped
          {reasons.length > 0 && (
            <>: {reasons.map(([reason, n]) => `${n.toLocaleString()} ${SKIP_LABELS[reason] ?? reason}`).join(", ")}</>
          )}
        </p>
      )}
    </section>
  );
}
