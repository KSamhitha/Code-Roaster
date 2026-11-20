import { ImageResponse } from "next/og";

import { firstSentence, getSavedRoast } from "../../lib/api";

export const alt = "Code Roaster: Code Crimes score and the opening line of the roast";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// Same scale as the score card: 0-3 green, 4-6 amber, 7-10 red (higher is worse).
function scoreColor(score: number) {
  if (score <= 3) return "#4ade80";
  if (score <= 6) return "#fbbf24";
  return "#f87171";
}

// Link-preview crawlers give up after a few seconds, and a sleeping API (free hosting) takes ~50s
// to wake: past this, answer with the generic image instead of keeping the crawler waiting.
const LOOKUP_TIMEOUT_MS = 3_000;

// Satori (behind ImageResponse) only does flexbox: every element with more than one child
// needs display: flex.
export default async function Image({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const lookup = await getSavedRoast(id, LOOKUP_TIMEOUT_MS);
  const found = lookup.status === "ok" ? lookup.roast.result : null;
  // ImageResponse is cached for a year by default. Keep that for a real roast (saved roasts don't
  // change) and for a missing one, but don't let a fallback served while the API was down stick.
  const transient = lookup.status === "unreachable" || lookup.status === "error";

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "64px 72px",
          background: "#171717",
          color: "#fafafa",
        }}
      >
        <div style={{ display: "flex", fontSize: 32, fontWeight: 700, color: "#ea580c" }}>Code Roaster</div>

        {found ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
            <div style={{ display: "flex", alignItems: "baseline", fontSize: 96, fontWeight: 700, lineHeight: 1 }}>
              <span>Code Crimes:&nbsp;</span>
              <span style={{ color: scoreColor(found.score) }}>{found.score}</span>
              <span style={{ color: "#a3a3a3", fontSize: 64 }}>/10</span>
            </div>
            <div style={{ display: "flex", fontSize: 44, lineHeight: 1.3, color: "#e5e5e5", maxWidth: 1056 }}>
              {`“${firstSentence(found.roast, 150)}”`}
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", fontSize: 72, fontWeight: 700 }}>Code roasts with real fixes</div>
        )}

        <div style={{ display: "flex", fontSize: 26, color: "#a3a3a3" }}>
          0 = spotless, 10 = crime scene · grounded in ESLint and Ruff
        </div>
      </div>
    ),
    { ...size, headers: transient ? { "cache-control": "no-store" } : undefined },
  );
}
