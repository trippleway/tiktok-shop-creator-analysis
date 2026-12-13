# "Ask the data" Worker

A small Cloudflare Worker that sits between the public dashboard (`docs/index.html`) and the Claude API. The dashboard sends a question; the Worker asks Claude to answer it **only from the summary tables** in `src/tables.js` and returns the answer with the names of the tables it used.

The Claude API key is stored only in the Worker, as an encrypted Cloudflare secret. It is never in this repository or in the dashboard page.

## What it does

- **Model:** `claude-haiku-5-5` at low effort, with a 1,500-token output cap.
- **Answers only from the tables.** The system prompt holds every published summary table (built by `python -m src.build_dashboard`). It tells Claude to:
  - use only numbers that appear in the tables and name the tables it used;
  - give no causal claims;
  - turn down out-of-scope questions (other categories or countries, individual creators, forecasts).
- **Structured output.** Answers come back as JSON (`answer`, `tables_used`, `in_scope`). The Worker drops any table name that is not a real table before replying.
- **Cost controls:**
  - only the dashboard's origin may call it (`ALLOWED_ORIGINS`);
  - questions are limited to 300 characters;
  - a daily cap (`DAILY_CAP`, default 100 questions per UTC day) is counted in Workers KV;
  - the system prompt is cached between calls.
- **Cost estimate:**
  - The system prompt is about 5,000 tokens.
  - At Haiku 5.5 prices ($0.10 per million input tokens, $0.50 per million output tokens), a question costs about $0.001 or less.
  - At the default cap of 100 questions a day, that is under about $0.15 a day.
  - Also set a monthly spend limit in the Claude Console as a backstop.

## Setup (one time)

You need a free Cloudflare account, Node.js 18 or later (`brew install node` on macOS) and a Claude API key from the [Claude Console](https://console.anthropic.com).

```bash
cd worker
npm install
npx wrangler login                              # opens a browser to sign in to Cloudflare
npx wrangler kv namespace create ASK_COUNTER    # prints an id
```

Paste the printed id into `wrangler.toml` (replace `REPLACE_WITH_KV_NAMESPACE_ID`). Then store the API key as a secret. Wrangler asks for it at a prompt, so it never appears in a file or your shell history.

```bash
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler deploy                             # prints https://ask-creator-data.<your-subdomain>.workers.dev
```

Connect the dashboard to the Worker and rebuild it:

```bash
cd ..
echo "https://ask-creator-data.<your-subdomain>.workers.dev" > worker/public_url.txt
python -m src.build_dashboard
```

Then commit `docs/index.html` and `worker/public_url.txt`. The Worker URL is public by design; the key is not in it.

## Updating

After the summary tables change, run `python -m src.build_dashboard`. It rewrites both the page and `src/tables.js`. Then run `npx wrangler deploy` again so the Worker answers from the new tables.

## Testing locally

Create `worker/.dev.vars` (gitignored) with:

```
ANTHROPIC_API_KEY=...
ALLOWED_ORIGINS=http://localhost:8000
```

Then run `npx wrangler dev`. Serve the page from the repository root with `python -m http.server 8000 --directory docs`. Build the page with `--worker-url http://localhost:8787` first, and change it back before committing.

To turn the service off, run `npx wrangler delete` or set `DAILY_CAP = "0"` and redeploy.
