// Public URL of this site, for absolute links: share links and og:image URLs on /r/<id>.
// Set NEXT_PUBLIC_SITE_URL on Vercel (e.g. https://code-roaster.vercel.app). It's inlined at build
// time, so redeploy after changing it.
const configured = process.env.NEXT_PUBLIC_SITE_URL?.trim().replace(/\/+$/, "") || undefined;

// Server-side fallback when NEXT_PUBLIC_SITE_URL isn't set: Vercel's production domain (set
// automatically on Vercel), then localhost for development.
export const SITE_URL =
  configured ??
  (process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}`
    : "http://localhost:3000");

// In the browser, the current origin is the best fallback (VERCEL_* vars aren't inlined there).
export function shareUrl(id: string): string {
  const base = configured ?? (typeof window !== "undefined" ? window.location.origin : SITE_URL);
  return `${base}/r/${id}`;
}
