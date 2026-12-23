# News Agent

A personal AI news aggregator. It collects news from RSS feeds, writes a headline and a 2–3 line intro for each story with an LLM, and sorts stories into categories **you** define. Reports about the same event become one story, stories on later days join it in a timeline, your ratings reorder the feed, Telegram brings a morning digest and alerts, and you can ask questions and get answers with sources. Claude and other assistants can read it all through an MCP server.

**Status:** All five phases are built. Hosting needs your own accounts: see [docs/DEPLOY.md](docs/DEPLOY.md). [TASKS.md](TASKS.md) has the roadmap, [ARCH.md](ARCH.md) the design.

## Features

- **Your categories.** Categories are data, not code: add "Cricket" with a one-line description and recent articles are re-sorted into it in the background.
- **Summaries you can skim.** Every article gets a plain headline and a 2–3 line intro from an LLM, in one call that also picks its categories.
- **One story per event.** Reports of the same event from different sources merge into one story, with every source a click away.
- **Timelines.** Stories on later days that continue a saga are linked, with one line per chapter.
- **A feed ranked for you.** Likes and dislikes move the feed at once; recency, coverage and source weight count too.
- **Chat with your news.** Ask a question and get a streamed answer with numbered sources, from hybrid search over article text.
- **Watchlist and Telegram.** Get an alert when a person, company or topic you watch is in the news, and a morning digest.
- **MCP server.** Claude Desktop and other assistants can read your news through five read-only tools.
- **Dashboard.** A monochrome Next.js app: an animated front page that replays the pipeline on real stories, story pages with timelines, chat, watchlist and category editor. Accessible (keyboard, screen readers, reduced motion) and mobile-first.
- **Zero hosting cost.** Free tiers only (Vercel, Render, Supabase, GitHub Actions, free LLM quotas), and every LLM call is logged with tokens and price.

## Architecture

```mermaid
flowchart LR
    RSS[RSS feeds] --> P
    subgraph P["Pipeline · GitHub Actions, every 3 h"]
        direction LR
        F[Fetch] --> S[Summarize +<br/>categorize] --> E[Embed] --> C[Merge into<br/>stories] --> T[Link into<br/>timelines] --> A[Alerts] --> I[Index<br/>for chat]
    end
    P --> DB[(Postgres<br/>pgvector + full text)]
    LLM[LLM router<br/>NVIDIA → Gemini → Groq] <--> P
    DB --> API[FastAPI]
    LLM <--> API
    API --> WEB[Next.js dashboard]
    API --> MCP[MCP server] --> AI[Claude Desktop]
    A --> TG[Telegram]
```

| Part | What it does | Built with |
|---|---|---|
| Pipeline | Fetches, summarizes, embeds, merges and indexes; safe to re-run | Python, asyncio, GitHub Actions cron |
| Agent pipeline | The same steps as a graph, with a fact check of every summary | LangGraph (optional) |
| LLM router | Tries providers in order, asks for JSON checked by a Pydantic schema, logs each call | NVIDIA, Gemini, Groq |
| Database | Articles, stories, threads, ratings, vectors and full-text index | Postgres + pgvector (Supabase) |
| API | Feed, stories, timelines, categories, watchlist, streamed chat; bearer token | FastAPI, Pydantic v2 |
| Dashboard | Server-rendered pages; every change goes through server actions, so the API token never reaches the browser | Next.js App Router, Tailwind, React Bits |
| MCP server | Read-only tools over the API, stdio | Official `mcp` SDK |

[ARCH.md](ARCH.md) explains each part and the decisions behind it.

## Working principle

**Writing: once per article, in the pipeline.** Everything that costs an LLM or embedding call happens here, once.

1. **Fetch.** Read each RSS feed with a proper User-Agent and rate limits. Articles are unique by a hash of their canonical URL, so a re-run adds nothing twice.
2. **Summarize and categorize.** One structured LLM call per article returns the headline, the intro and the matching categories, chosen from the `categories` table. Article text is untrusted: it goes inside a randomly delimited block and the model is told to treat it as data. The result is cached by content hash.
3. **Embed.** Each article becomes a vector.
4. **Merge into stories.** An article whose vector is close enough to a recent story joins it; otherwise it starts one. A story with several reports gets one merged summary.
5. **Link into timelines.** A new story close to an earlier one (at least 12 hours later, similar vector, and two shared names or a clearly closer vector) joins its thread, and the LLM writes one line per chapter. Dates come from the stories, never from the model.
6. **Alerts.** Watched names and topics are matched against new stories and sent to Telegram.
7. **Index for chat and prune.** Article text is cut into chunks for search; old text and vectors are removed to stay inside the free database.

Each step runs on its own: if one fails, the rest still run, and the next run finishes the work.

**Reading: cheap, at request time.**

- **Ranking** is a SQL expression, computed while reading, so recency is never stale and a rating changes the feed at once. It adds interest (closeness to the stories you liked, away from those you disliked), recency (12-hour half-life), coverage (how many sources) and source weight.
- **Chat** is the only read that calls the LLM: it turns the question into a query and filters, searches with keywords and vectors merged by reciprocal rank fusion, reorders the top hits with a cross-encoder, and streams an answer that cites its sources by number.

`python -m app.pipeline.run_agents` runs the same pipeline as a LangGraph graph with a fact check of every summary, to compare the two (see [Measured quality](#measured-quality)).

## Run it locally

You need Python 3.11+, Node 22+, Docker, and an [NVIDIA API key](https://build.nvidia.com), which covers summaries, chat and embeddings.

```bash
cp .env.example backend/.env        # then add your key
docker compose up -d --wait         # Postgres + pgvector on port 5433

cd backend
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -e ".[dev,local]"

alembic upgrade head                # create the tables
python -m app.seed                  # default categories and sources
python -m app.pipeline.run_pipeline --max-articles 20
uvicorn app.main:app --reload       # API docs at http://127.0.0.1:8000/docs
```

In a second terminal, start the dashboard and open http://localhost:3000:

```bash
cd frontend
npm install
npm run dev
```

Make your own category under **Categories**, or through the API. Recent articles are re-sorted in the background:

```bash
curl -X POST http://127.0.0.1:8000/categories -H "Content-Type: application/json" \
  -d '{"name": "Cricket", "description": "Cricket matches, players and tournaments"}'
curl "http://127.0.0.1:8000/articles?category=cricket"
```

Without login settings the dashboard is open to anyone who can reach it, so keep this setup on your own machine. To put it online for free, follow [docs/DEPLOY.md](docs/DEPLOY.md).

## Use it from Claude

The MCP server gives assistants five read-only tools: `list_categories`, `get_top_news`, `search_news`, `ask_news` and `get_story_timeline`. It calls the API, so start that first.

```bash
cd backend
pip install -e ".[mcp]"
npx @modelcontextprotocol/inspector python -m app.mcp.server   # try the tools in a browser
```

For Claude Desktop, add this to `claude_desktop_config.json` (Settings → Developer → Edit Config), with your own paths, then restart Claude:

```json
{
  "mcpServers": {
    "news-agent": {
      "command": "C:/path/to/auto-news/backend/.venv/Scripts/python.exe",
      "args": ["-m", "app.mcp.server"],
      "cwd": "C:/path/to/auto-news/backend",
      "env": { "MCP_API_URL": "http://127.0.0.1:8000" }
    }
  }
}
```

On macOS and Linux the interpreter is `.venv/bin/python`. For a hosted API, set `MCP_API_URL` to its address and `API_TOKEN` to its token. Then ask Claude "What's new in tech today?".

## Checks

```bash
cd backend
ruff check . && ruff format --check . && mypy app evals
pytest                              # needs the Docker database; no API keys
python -m evals.run_summary_eval    # real LLM calls, uses quota
python -m evals.run_cluster_eval    # embedding calls
python -m evals.run_thread_eval     # embedding calls
python -m evals.run_agent_eval      # real LLM calls, about 3 per case

cd ../frontend
npm run lint && npm run typecheck && npm test && npm run build
```

## Measured quality

Measured on 20 December 2026 with the local embedding model `BAAI/bge-base-en-v1.5`, and for duplicates also with Gemini. Numbers for the NVIDIA default are still to be measured.

**Search for chat:** 50 questions about 381 real articles, worded differently from the headlines.

| Search | Recall@5 | MRR |
|---|---|---|
| Keywords only | 0.90 | 0.77 |
| Vectors only | 1.00 | 0.95 |
| Hybrid (RRF) | 1.00 | 0.90 |
| Hybrid + cross-encoder | 1.00 | 0.94 |

On this set, vectors alone put the right article first most often. Keywords are kept for exact names and for when embedding is unavailable. The set is small and its wording favours vectors, so it cannot show what keywords add for rare names.

**Merging duplicates:** 60 hand-written pairs, including near misses such as two matches of one series. No different stories are merged with either model. The local model finds 96% of the duplicates (threshold 0.80), `gemini-embedding-2` finds all of them (0.89).

**Timelines:** 30 hand-written pairs of stories on different days, half of them chapters of one saga (a firing, then the return) and half only on the same topic. Measured on 22 December 2026 on story similarity alone; the pipeline also asks for two shared tags or a clearly closer match.

| Model | Threshold | Precision | Recall |
|---|---|---|---|
| `BAAI/bge-base-en-v1.5` (local) | 0.60 | 0.93 | 0.93 |
| `gemini-embedding-2` | 0.80 | 1.00 | 1.00 |

The hardest negative for both is Nepal's cricket and football teams winning in the same week: similar words, unrelated sagas. NVIDIA's embedding endpoint was down on that day, so its thresholds are still estimates.

On real data (204 stories, Gemini, 23 December 2026) the first rule made 19 threads, and two kinds of mistakes showed up. Reports of one game a few hours apart became "chapters": duplicates the merge step had missed. Stories that only shared a topic, such as two NFL games, were linked too; their similarity (0.80–0.89) overlaps that of true chapters, so raising the threshold would lose real sagas. Asking for 12 hours between chapters and two shared tags left 13 threads, 12 of them real sagas (a Test series, the Crimea bridge strikes, a no-confidence vote); the odd one out joins two volleyball profiles.

**Agents vs linear pipeline:** the 8 summary cases, run through the plain summary call and through the agent path (summary, fact check, one rewrite if the check fails).

| Path | Cases passed | Flagged by the check | LLM calls | Tokens | Seconds |
|---|---|---|---|---|---|
| Linear | 7/8 | – | 8 | 5,335 | 22.5 |
| Agents | 6/8 | 0 | 16 | 8,190 | 37.7 |

The check found no unsupported claims in these short, clear cases, so here it only doubled the calls and the time. One case failed on a different category pick: the two paths got different first drafts, and the check is not involved. These cases were written to test categories, not hallucinations, so a fair verdict on the checker needs cases built to provoke invented facts. Until then the linear pipeline stays in cron.

**Cost:** nothing so far. Every provider runs on its free tier, and `llm_calls` logs each call with tokens and price. The busiest day had 401 calls and about 379,000 tokens.

To repeat the search eval, see the top of `backend/evals/run_rag_eval.py`. The article texts are not in this repository because they belong to their publishers.

## Credits

Inspired by [finaldie/auto-news](https://github.com/finaldie/auto-news) by finaldie (MIT), which showed how far an LLM can take a personal news reader. This is an independent rebuild with its own architecture: Postgres with pgvector instead of Milvus and Notion, a Next.js dashboard, and no code taken from it.

## License

[MIT](LICENSE)
