// Fake API for testing the "waking up" states locally (share page /r/[id], main page, OG image).
// For SLEEP_S seconds after its first request it acts like a sleeping Render free-plan service:
// bare HTML 503s with no CORS headers, or no answer at all with HANG=1. After that it serves
// GET /health, GET /roasts/abc (a saved paste roast), 404 for other ids, and POST /roast.
//
// Run (port 8765):
//   SLEEP_S=20 node web/scripts/mock-api.mjs           (PowerShell: $env:SLEEP_S="20"; node web/scripts/mock-api.mjs)
//   SLEEP_S=999 HANG=1 node web/scripts/mock-api.mjs   never answers: OG fallback, 90s give-up
// Then start the web app against it and open http://localhost:3000/r/abc:
//   NEXT_PUBLIC_API_URL=http://localhost:8765 API_URL=http://localhost:8765 npm run dev
// Restart the mock to make it sleep again.
import http from "node:http";
const SLEEP_S = Number(process.env.SLEEP_S ?? 20);
const HANG = process.env.HANG === "1";
let wokeAt = null;
const code = "function getUser(users, id) {\n  var result;\n\n  for (var i = 0; i <= users.length; i++) {\n    if (users[i].id == id) result = users[i];\n  }\n}\n";
const result = { score: 7, categories: { bugs: 8, readability: 5, naming: 4, best_practices: 7 },
  roast: "This loop walks off the end of the array. Bold.", issues: [],
  verification: { dropped_invented_linter: 0, dropped_bad_line: 0, dropped_missing_input: 0, score_inconsistent: false } };
const saved = { id: "abc", created_at: "2026-11-20T10:00:00Z", source_type: "paste", source_ref: null,
  language: "javascript", level: "medium", code, files: null, model: "mock", result };
const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Content-Type" };
http.createServer((req, res) => {
  if (wokeAt === null) wokeAt = Date.now() + SLEEP_S * 1000;
  const asleep = Date.now() < wokeAt;
  console.log(new Date().toISOString().slice(11, 19), req.method, req.url, asleep ? "ASLEEP" : "awake");
  if (req.method === "OPTIONS") { res.writeHead(204, cors); return res.end(); }
  if (asleep) {
    if (HANG) return; // never answers
    res.writeHead(503, { "Content-Type": "text/html" }); return res.end("<html>Service waking</html>");
  }
  const json = (status, body) => { res.writeHead(status, { ...cors, "Content-Type": "application/json" }); res.end(JSON.stringify(body)); };
  if (req.url === "/health") return json(200, { status: "ok" });
  if (req.url === "/roasts/abc") return json(200, saved);
  if (req.url?.startsWith("/roasts/")) return json(404, { error: "Roast not found." });
  if (req.method === "POST" && req.url === "/roast") {
    return json(200, { ...result, findings: [], linter_ok: true, linter: "eslint", linter_error: null, model: "mock", served_by_fallback: false, id: null, save_error: null });
  }
  json(404, { error: "nope" });
}).listen(8765, () => console.log("mock api on 8765, asleep for", SLEEP_S, "s after first request"));
