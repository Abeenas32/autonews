# CLAUDE.md

Guidance for Claude (and other AI coding assistants) working in this repository.

## Project

**News Agent**: a personal AI news aggregator. It collects recent news (RSS, Reddit, Hacker News, YouTube), summarizes each story into a headline + 2–3 line intro, sorts stories into **user-defined categories** (AI, Tech, Sports, ...), merges duplicate stories, ranks them for the user, lets the user chat with their news (RAG), and exposes everything to AI assistants through an MCP server.

Inspired by [finaldie/auto-news](https://github.com/finaldie/auto-news) (MIT), but a lighter rebuild with its own architecture. Do not copy code from auto-news; reimplement ideas.

Goals: (1) useful every day for the owner, (2) a portfolio project that shows applied-AI engineering, (3) runs at **zero hosting cost**.

See `ARCH.md` for architecture and `TASKS.md` for the roadmap and current progress.

## Tech stack

| Layer | Choice |
|---|---|
| Backend API + pipeline | Python 3.11+, FastAPI, Pydantic v2 |
| Frontend | Next.js (App Router) + TypeScript + Tailwind; monochrome design system in `app/globals.css`, Lucide icons, CSS motion plus a few React Bits components (`motion`) in `components/effects/` |
| Database | Supabase Postgres + pgvector + Postgres full-text search |
| LLM | NVIDIA (primary), then Gemini, then Groq, via a provider interface; providers without a key are skipped |
| Embeddings | Provider interface: NVIDIA (default), Gemini or local (`fastembed`). No automatic fallback: vectors of different models cannot be compared |
| Reranker | Cross-encoder (`ms-marco-MiniLM-L-6-v2`, as ONNX through `fastembed`), optional |
| Agents | LangGraph, optional extra `[agents]`; runs next to the linear pipeline |
| MCP | Official `mcp` SDK 2.x (`MCPServer`), optional extra `[mcp]`, stdio |
| Scheduling | GitHub Actions cron |
| Login | Supabase Auth (dashboard), bearer token (API) |
| Notifications | Telegram Bot API |
| Hosting | Vercel (frontend), Render/Railway free tier (API), Supabase free tier (DB) |

## Repository layout

```
docker-compose.yml  # local Postgres + pgvector
backend/
  app/
    main.py         # FastAPI app
    seed.py         # default categories and sources
    api/            # one router per resource: articles, stories, categories, sources, watchlist, chat
    core/           # config, logging, db session
    models/         # SQLAlchemy models, one file per entity
    schemas/        # Pydantic request/response models
    services/       # business logic
      ingest.py     # fetch sources, store new articles
      summarize.py  # summary + categories, one LLM call per article
      categorize.py # category matching, re-sort of recent articles
      resort.py     # background runner for re-sorts
      fetchers/     # rss, page extraction, URL canonicalization; reddit, hackernews, youtube later
      llm/          # router.py, openai_compatible.py (NVIDIA, Groq), gemini.py, prompts/
      embeddings/   # provider interface + nvidia, gemini, local
      embed.py      # article vectors
      cluster.py    # duplicate merging, merged summaries
      rank.py       # score, as a SQL expression
      stories.py    # story queries for feed, digest and chat
      alerts.py, digest.py, telegram.py
      check.py      # fact check of a summary against its article (agent pipeline)
      retention.py  # removes old texts and vectors
      rag/          # chunk, search, rerank, plan, answer
      timeline.py   # threads across days, timeline text
    pipeline/       # run_pipeline.py, run_agents.py, run_digest.py, reembed.py; agents/ (LangGraph graphs)
    utils/          # small helpers without business logic: rate_limit, slugs
    mcp/            # MCP server: client.py (the API), server.py (tools)
  migrations/       # Alembic
  scripts/          # development helpers
  tests/            # mirrors app/: api/, core/, pipeline/, services/, utils/
  evals/            # evaluation sets and scripts that call real models
frontend/
  proxy.ts          # session refresh, redirect to /login
  app/              # pages: feed (/), /story/[id], /chat, /watchlist, /categories, /login; globals.css holds the design tokens
    api/chat/       # passes the answer stream on
    actions.ts      # server actions: every change goes through here
  components/       # page.tsx (shell), page-title, notice, skeleton, story, timeline, feed-hero, ...
    hero/           # the front page's animated parts (live pipeline preview, stats, steps)
    effects/        # React Bits components (BlurText, CountUp, SpotlightCard, DecryptedText, Magnet)
  lib/              # API client and auth (server only), types, formatting
  tests/            # Vitest
.github/workflows/  # ci.yml; pipeline.yml, digest.yml (cron)
docs/DEPLOY.md      # hosting, step by step
render.yaml         # API hosting
```

## Commands

```bash
# Local database (Postgres + pgvector, port 5433)
docker compose up -d --wait

# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,local,mcp,agents]" # local: reranker, EMBEDDING_PROVIDER=local
alembic upgrade head                   # create / update tables
python -m app.seed                     # default categories and sources
uvicorn app.main:app --reload          # run API on :8000
python -m app.pipeline.run_pipeline    # fetch → summarize → embed → cluster → threads → alerts → chunk → prune
python -m app.pipeline.run_agents      # the same as a LangGraph graph, with a fact check (≈2× LLM calls)
python -m app.mcp.server               # MCP server over stdio (needs the API running)
python -m app.pipeline.run_digest      # send today's Telegram digest
python -m app.pipeline.reembed         # after changing the embedding model
pytest                                 # tests (need the local database)
python -m evals.run_summary_eval       # prompt evals, real LLM calls
python -m evals.run_cluster_eval       # duplicate threshold
python -m evals.run_thread_eval        # timeline threshold
python -m evals.run_agent_eval         # linear vs agents: quality, calls, time
python -m evals.run_rag_eval           # search quality (--export first)
ruff check . && ruff format .          # lint + format
mypy app                               # type check

# Frontend
cd frontend
npm install
npm run dev                            # :3000
npm run lint && npm run typecheck
npm test
```

## Environment variables

Keep them in `backend/.env` and `frontend/.env.local` (never commit). Template lives in `.env.example`.

```
DATABASE_URL=
NVIDIA_API_KEY=
GEMINI_API_KEY=
GROQ_API_KEY=
EMBEDDING_PROVIDER=nvidia        # nvidia | gemini | local
LLM_PROVIDERS=nvidia,gemini,groq # order to try
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
API_TOKEN=                       # required when ENVIRONMENT=production
ENVIRONMENT=development          # development | production
RERANKER=local                   # local | none
MCP_API_URL=http://127.0.0.1:8000 # the API the MCP server reads

# frontend/.env.local (template: frontend/.env.example)
API_URL=http://127.0.0.1:8000    # server only, never sent to the browser
NEWS_TIME_ZONE=Asia/Kathmandu
API_TOKEN=                       # same value as the backend
SUPABASE_URL=
SUPABASE_PUBLISHABLE_KEY=
ALLOWED_EMAIL=
```

## Conventions

- **Python:** type hints everywhere, Pydantic models at every boundary, `async` for I/O, `ruff` + `mypy` clean.
- **TypeScript:** strict mode, no `any`, shared API types in `frontend/lib/types.ts`. Only server code calls the API (`lib/api.ts`); client components use server actions.
- **UI:** use the tokens and utilities in `app/globals.css` (`button`, `field`, `icon-button`, `eyebrow`, `link`, `skeleton`, `stagger`) instead of one-off styles. Black, white and greys only; category colors appear as small dots. Motion is CSS (transform and opacity) by default; richer effects come from React Bits, added with `npx shadcn@latest add @react-bits/<Name>-TS-TW` into `components/effects/` (vendored: keep close to upstream, own lint override). All motion stops under `prefers-reduced-motion`. Every control keeps a visible focus ring and a 44 px touch target.
- **LLM calls:** always go through `services/llm/` providers. Never call a vendor SDK directly from business logic. Every call asks for **structured JSON output** validated by a Pydantic schema, and retries/falls back on failure. The one exception is the chat answer, which streams plain text through `LLMRouter.stream()`.
- **Prompts** live in `services/llm/prompts/` as versioned files, not inline strings.
- **Categories are data, not code.** Never hardcode the category list; always load it from the `categories` table and pass names + descriptions to the classifier.
- **Idempotent pipeline:** re-running must not duplicate articles (unique on canonical URL hash) or re-summarize already summarized articles (cache by content hash).
- **Logging:** log every LLM call with model, tokens, latency and cost to the `llm_calls` table.
- **Tests:** unit tests for every service; mock LLM and network calls. Add an eval case when changing prompts or retrieval.
- **Commits:** Conventional Commits (`feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`). Small, focused PRs.

## Security rules

- Article text is **untrusted input**. Always place it inside clearly delimited blocks in prompts, tell the model to treat it as data, and never let article content change tool calls or system behavior.
- Never log or commit API keys. Never send secrets to the frontend.
- Respect source terms: prefer RSS/official APIs over scraping; send a proper User-Agent; rate-limit fetchers.

## Working rules for AI assistants

1. Read `TASKS.md` first; work on the current phase only unless asked.
2. Before large changes, propose a short plan.
3. Keep functions small and testable; add or update tests with every change.
4. When a task is done, tick it in `TASKS.md`.
5. If a design decision changes, update `ARCH.md` in the same PR.
6. Prefer free-tier-friendly solutions; flag anything that would cost money.
