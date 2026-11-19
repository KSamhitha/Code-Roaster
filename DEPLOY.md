# Deploying Code Roaster

The API goes on **Render** (Docker, from `api/Dockerfile` via `render.yaml`) and the web app on **Vercel**. Do them in this order, because each one needs the other's URL. All commands are PowerShell.

Throughout, replace:

- `API` with your Render URL, e.g. `https://code-roaster-api.onrender.com`
- `SITE` with your Vercel URL, e.g. `https://code-roaster.vercel.app`

Neither URL ends with a slash.

## 0. Before you start

1. **Push the code to GitHub** (`git push`). Render and Vercel deploy from the repo.
2. **Supabase:** the `roasts` table must exist. If you haven't already, run the SQL in `supabase/migrations/` once in the Supabase SQL editor. Have the **Project URL** and the **secret key** (`sb_secret_...`, Project Settings > API Keys) ready.
3. **Anthropic spend limit:** in the Anthropic Console (Settings > Limits), set a monthly spend limit, e.g. $10. The app's daily budget lives in memory and resets when the API restarts, so this is your hard backstop.
4. **Make an admin token** for `/stats` and save it in your password manager:

   ```powershell
   $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)
   ```

## Part 1: API on Render

### 1. Create the service from the Blueprint

Render dashboard > **New** > **Blueprint** > connect GitHub if asked > pick this repo. Render finds `render.yaml` and shows one web service, `code-roaster-api`.

- **If the repo isn't listed:** in Render's GitHub settings, give the Render app access to this repo (GitHub > Settings > Applications > Render > Configure).
- **If Render says no Blueprint was found:** `render.yaml` must be at the repo root on the branch you picked. Check that it's pushed.

### 2. Fill in the secret variables

Render asks for the values marked `sync: false`:

| Variable | Value |
| --- | --- |
| `ANTHROPIC_API_KEY` | Your Claude API key (required) |
| `ADMIN_TOKEN` | The token from step 0.4 |
| `SUPABASE_URL` | `https://xxxx.supabase.co` (no `/rest/v1/`) |
| `SUPABASE_SECRET_KEY` | `sb_secret_...` |
| `GITHUB_TOKEN` | Optional. Fine-grained token with no permissions. Leave empty if you have none |
| `ALLOWED_ORIGINS` | For now: `http://localhost:3000`. You'll change it to `SITE` in step 10 |

The other variables (budget, limits, `TRUST_PROXY=true`, timeouts) already have values from `render.yaml`. Click **Apply** / **Deploy Blueprint**.

- **If you skipped a value by mistake:** open the service > **Environment**, add it, then **Save, rebuild, and deploy**.

### 3. Wait for the deploy

Open the service > **Logs**. The first Docker build takes about 5 to 10 minutes. A good start ends with:

```
INFO:roaster.api:startup model=claude-sonnet-5-5 daily_budget_usd=1.00 roast_limit=10/h repo_limit=3/h trust_proxy=True ...
INFO:     Uvicorn running on http://0.0.0.0:10000
```

- **`ANTHROPIC_API_KEY is not set` and `Application startup failed`:** the key is missing or empty. Add it under **Environment** and redeploy.
- **The build fails at `RUN node --version && ... eslint ... && ruff --version`:** a linter failed to install. Run the same build locally (`docker build -f api/Dockerfile -t code-roaster-api .`) to see the full error.
- **`Supabase is not configured ... share links are disabled`:** expected only if you left Supabase empty. Otherwise check both `SUPABASE_` values.
- **The deploy times out on the health check:** look for a Python traceback in the logs. The container listens on `$PORT`, which Render sets, so don't set `PORT` yourself.

### 4. Check /health

Copy the service URL from the top of the Render page (this is `API`), then:

```powershell
Invoke-RestMethod API/health
```

Expected: `status : ok`.

- **It hangs for about a minute, then answers:** that's normal on the free plan. The instance was asleep.
- **404 or "Not Found" from Render:** the URL is wrong, or the deploy hasn't gone live yet. Check the service's **Events** tab.

### 5. Check /stats is protected

```powershell
$token = "PASTE-ADMIN-TOKEN"
Invoke-RestMethod API/stats -Headers @{ Authorization = "Bearer $token" }   # should print today / since_start
Invoke-WebRequest API/stats -UseBasicParsing                                 # should fail with 401
```

- **404 with the token:** `ADMIN_TOKEN` isn't set on Render. Add it and redeploy.
- **401 with the token:** the value differs. Watch for extra spaces or quotes, and paste again.

### 6. Check the client IP Render passes on (one time)

Rate limits are per client IP, read from the right of `X-Forwarded-For`. Confirm that Render's chain puts your IP where the API expects it:

1. **Environment** > set `LOG_LEVEL` to `DEBUG` > **Save, rebuild, and deploy**.
2. Send one cheap request (it costs nothing, because the bad URL is rejected before Claude):

   ```powershell
   try { Invoke-RestMethod API/roast-repo -Method Post -ContentType "application/json" -Body '{"repo_url":"x","level":"mild"}' } catch { $_.ErrorDetails.Message }
   (Invoke-RestMethod https://api.ipify.org)   # your public IP
   ```

3. In the Render logs, find the `client_ip key=... forwarded_for=[...]` line:
   - **If `key` is your public IP:** done. Set `LOG_LEVEL` back to `INFO` and redeploy.
   - **If `key` is some other address and your IP is further left in `forwarded_for`:** count your IP's position from the right (right-most = 1) and set `TRUSTED_PROXY_HOPS` to that number. Redeploy and check again. Until you fix it, everyone shares one rate-limit bucket. That's annoying, but not a bypass.
   - **If your IP isn't in the list at all:** tell me what the line shows. The client IP would have to come from a different header.

## Part 2: Web app on Vercel

### 7. Import the project

Vercel dashboard > **Add New** > **Project** > import this GitHub repo, then:

| Setting | Value |
| --- | --- |
| **Root Directory** | `web` (click **Edit** next to it) |
| **Framework Preset** | `Next.js` (detected once the root is `web`) |
| Build / Output / Install commands | Leave the defaults |
| **Project Name** | e.g. `code-roaster`. It decides the URL: `https://code-roaster.vercel.app` if that name is free |

### 8. Set the environment variables

Under **Environment Variables**, before the first deploy:

| Variable | Value |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | `API` (your Render URL) |
| `NEXT_PUBLIC_SITE_URL` | `SITE`, i.e. `https://<project-name>.vercel.app` |

Both are baked into the build, so **redeploy after any change** (Deployments > ... > **Redeploy**).

### 9. Deploy

Click **Deploy** and wait for "Congratulations". Note the production domain shown on the project page.

- **If the production domain differs from what you entered for `NEXT_PUBLIC_SITE_URL`** (for example, the name was taken and Vercel added a suffix): fix the variable and redeploy.
- **The build fails with "No Next.js version detected" or can't find `package.json`:** the Root Directory isn't `web`. Settings > General > Root Directory.
- **The build fails on a type or lint error:** run `cd web; npm run build` locally to see the same error.

## Part 3: Connect them

### 10. Allow the site on the API

Render > service > **Environment** > set `ALLOWED_ORIGINS` to `SITE` exactly (with `https://`, no trailing slash). To keep local development working as well, use `SITE,http://localhost:3000`. Then **Save, rebuild, and deploy** and wait for the startup log line, which now shows `allowed_origins=SITE`.

Check CORS from PowerShell:

```powershell
$r = Invoke-WebRequest API/roast -Method Options -UseBasicParsing -Headers @{ Origin = "SITE"; "Access-Control-Request-Method" = "POST" }
$r.Headers["Access-Control-Allow-Origin"]   # must print SITE
```

- **400 "Disallowed CORS origin":** `ALLOWED_ORIGINS` doesn't exactly match `SITE`. Compare letter by letter.

### 11. Test the live site

Open `SITE` in a browser:

1. Paste a small snippet and click **Roast**. A roast appears in about 10 to 30 seconds (about a minute if Render was asleep).
   - **"Could not reach the API at ...":** open DevTools > Console. A CORS error means you should redo step 10. A wrong URL means you should fix `NEXT_PUBLIC_API_URL` and redeploy Vercel.
   - **"Daily roast budget used up":** check `/stats`. The budget resets at 00:00 UTC.
   - **"The roast took too long, please try again.":** the request hit its deadline (150s, or 210s for repos). One-off: retry. Often: check `/stats` (`llm_timeouts`) and the Render logs for `llm_timeout` lines. Each timeout is charged a worst-case estimate against the daily budget: about $0.05 to $0.11 for a snippet, and up to about $0.34 for a large repo.
   - **"The model returned an invalid roast twice: the output was cut off (max_tokens)...":** the roast hit its output cap twice. If it happens often (check the Render logs for `stop=max_tokens`), raise `MAX_TOKENS` or `REPO_MAX_TOKENS` on Render.
2. Tick **Create a share link**, roast again, and open the link in a private window. The page should start with `SITE/r/`.
   - **The save error says Supabase is not configured:** check the `SUPABASE_` values on Render.
3. On the share page, view the source (Ctrl+U) and find `og:image`. It must start with `SITE`, not `localhost`.
   - **It says localhost:** `NEXT_PUBLIC_SITE_URL` is missing or wrong on Vercel. Fix it and redeploy.
4. Paste a public repo URL and roast it. Remember that repo roasts are limited to 3 per hour per IP.
5. Check `/stats` again (step 5): `today.roasts` and `cost_usd` should have gone up.

### 12. Finish

- Put the live URL into the README's "Live demo" line.
- Vercel **Preview** deployments have other URLs, so the API will refuse them (CORS). Test on the production URL, or add a preview URL to `ALLOWED_ORIGINS` temporarily.

## Good to know

- **Limits are per instance and in memory.** A restart (a redeploy, or the free plan waking from sleep) resets the rate limits, today's spend and `/stats`. The Anthropic Console spend limit from step 0.3 is the hard cap.
- **To turn roasting off fast,** set `DAILY_BUDGET_USD=0` on Render and save.
- **To read stats:** `Invoke-RestMethod API/stats -Headers @{ Authorization = "Bearer $token" } | ConvertTo-Json -Depth 5`.
