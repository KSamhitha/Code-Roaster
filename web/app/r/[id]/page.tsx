import type { Metadata } from "next";
import { cache, Suspense } from "react";

import { RoastNotFound, RoastYourOwn, SavedRoastView } from "../../components/saved-roast";
import { getSavedRoast } from "../../lib/api";
import { fallbackMetadata, roastMetadata } from "./share-metadata";
import { WakingRoast } from "./waking-roast";

// One API lookup per request, shared by generateMetadata and the page (so a sleeping API is only
// waited on once).
const lookupRoast = cache((id: string) => getSavedRoast(id));

// Streams in with the page (it already waits on the API inside <Suspense>); link-preview bots get
// it in <head>. Missing or unreachable roasts get the generic preview.
export async function generateMetadata({ params }: PageProps<"/r/[id]">): Promise<Metadata> {
  const { id } = await params;
  const lookup = await lookupRoast(id);
  return lookup.status === "ok" ? roastMetadata(lookup.roast) : fallbackMetadata;
}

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

async function SharedRoast({ params }: { params: PageProps<"/r/[id]">["params"] }) {
  const { id } = await params;
  const lookup = await lookupRoast(id);

  switch (lookup.status) {
    case "ok":
      return <SavedRoastView roast={lookup.roast} />;
    case "missing":
      return <RoastNotFound />;
    case "unreachable":
      // Probably asleep on free hosting: the browser keeps trying for up to 90s.
      return <WakingRoast id={id} />;
    case "error":
      return (
        <p className="text-red-600">
          Couldn&apos;t load this roast right now: {lookup.message} Try again in a moment.
        </p>
      );
  }
}
