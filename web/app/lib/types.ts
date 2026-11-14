// Shapes returned by the API (api/app/main.py). Keep in sync with the Pydantic models there.

export type Language = "javascript" | "typescript" | "python";
export type Level = "mild" | "medium" | "savage";
export type Source = "linter" | "suspected" | "opinion";

export type Finding = {
  tool: string;
  rule: string;
  line: number;
  column: number;
  message: string;
  severity: "error" | "warning";
};

export type Issue = {
  source: Source;
  file?: string | null; // repo roasts only
  line: number | null;
  rule: string | null;
  title: string;
  explanation: string;
  failing_input: string | null;
  fix: string;
};

export type Categories = { bugs: number; readability: number; naming: number; best_practices: number };

export type Verification = {
  dropped_invented_linter: number;
  dropped_bad_line: number;
  dropped_missing_input: number;
  dropped_bad_file?: number;
  score_inconsistent: boolean;
  category_inconsistent?: boolean;
};

type RoastCore = {
  roast: string;
  score: number;
  categories: Categories;
  issues: Issue[];
  verification: Verification;
  model: string;
  served_by_fallback: boolean;
  // Only set when the request asked to save (share link).
  id: string | null;
  save_error: string | null;
};

export type RoastResult = RoastCore & {
  findings: Finding[];
  linter_ok: boolean;
  linter: string;
  linter_error: string | null;
};

export type RepoFileResult = {
  path: string;
  language: Language;
  findings: Finding[];
  linter_ok: boolean;
  linter: string;
  linter_error: string | null;
  facts: { line_count: number };
};

export type RepoRoastResult = RoastCore & {
  repo: string;
  repo_url: string;
  branch: string;
  files: RepoFileResult[];
  skipped: Record<string, number>;
  skipped_total: number;
  tree_truncated: boolean;
};

// GET /roasts/{id}
export type SavedRoast = {
  id: string;
  created_at: string;
  source_type: "paste" | "repo";
  source_ref: string | null;
  language: string | null;
  level: Level | null;
  code: string | null;
  files: string[] | null;
  model: string | null;
  result: {
    score: number;
    categories: Categories;
    roast: string;
    issues: Issue[];
    verification: Verification;
    repo?: string;
    branch?: string;
    skipped_total?: number;
  };
};
