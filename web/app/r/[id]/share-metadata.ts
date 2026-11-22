import type { Metadata } from "next";

import { firstSentence } from "../../lib/api";
import type { SavedRoast } from "../../lib/types";

// Link-preview metadata for /r/[id]. The og:image comes from opengraph-image.tsx in this folder
// (file-based metadata wins over these fields, so it isn't set here).

const SITE_NAME = "Code Roaster";
const GROUNDED = "Grounded in ESLint and Ruff.";
// Previews cut descriptions somewhere past ~160 characters; under ~120 wastes the space.
const DESCRIPTION_MIN = 120;
const DESCRIPTION_MAX = 160;

const FALLBACK_TITLE = "A Code Roaster roast";
const FALLBACK_DESCRIPTION = `A Code Crimes score from 0 to 10, a roast of the code, and real fixes for what's wrong with it. ${GROUNDED}`;

// Same tags for every crawler: Open Graph (Slack, Discord, LinkedIn...) and the Twitter/X card.
function build(title: string, description: string): Metadata {
  return {
    title,
    description,
    openGraph: { title, description, siteName: SITE_NAME, type: "article" },
    twitter: { card: "summary_large_image", title, description },
  };
}

// Missing, unreachable or failed lookups all get the generic preview.
export const fallbackMetadata: Metadata = build(FALLBACK_TITLE, FALLBACK_DESCRIPTION);

export function roastMetadata(roast: SavedRoast): Metadata {
  return build(roastTitle(roast), roastDescription(roast));
}

// "Code Crimes: 8/10 · Code Roaster", or "owner/repo: Code Crimes 8/10 · Code Roaster".
export function roastTitle(roast: SavedRoast): string {
  const score = `${roast.result.score}/10`;
  const repo = roast.source_type === "repo" ? repoName(roast) : null;
  return repo ? `${repo}: Code Crimes ${score} · ${SITE_NAME}` : `Code Crimes: ${score} · ${SITE_NAME}`;
}

function repoName(roast: SavedRoast): string | null {
  if (roast.result.repo) return roast.result.repo;
  // Older rows may lack result.repo: take owner/repo from the GitHub URL.
  const match = roast.source_ref?.match(/^https:\/\/github\.com\/([^/]+\/[^/]+)/);
  return match ? match[1] : null;
}

// The roast's first sentence plus GROUNDED, aiming for DESCRIPTION_MIN-DESCRIPTION_MAX characters:
// a long sentence is shortened, and a short one gets the score, then the issue count, added while
// it's under DESCRIPTION_MIN and they fit.
export function roastDescription(roast: SavedRoast): string {
  const { score, issues } = roast.result;
  let sentence = firstSentence(roast.result.roast, DESCRIPTION_MAX - GROUNDED.length - 1);
  if (!sentence) return FALLBACK_DESCRIPTION;
  if (!/[.!?…]$/.test(sentence)) sentence += ".";

  const extras = [
    `Code Crimes: ${score}/10 (0 is spotless, 10 is a crime scene).`,
    issues.length > 0 ? `${issues.length} ${issues.length === 1 ? "issue" : "issues"}, each with a fix.` : null,
  ];
  const parts = [sentence];
  const text = (more: string[] = []) => [...parts, ...more, GROUNDED].join(" ");
  for (const extra of extras) {
    if (text().length >= DESCRIPTION_MIN) break;
    if (extra && text([extra]).length <= DESCRIPTION_MAX) parts.push(extra);
  }
  return text();
}
