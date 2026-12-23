# TASKS.md

Roadmap for features 1–12. Tick items as they are done. Each phase ends with something working.

**Current phase:** All phases are built. Open items need accounts, keys or a recording: see [docs/DEPLOY.md](docs/DEPLOY.md).

---

## Phase 1 — Basic news reader
Features: source fetching, LLM summaries, custom categories, auto-categorization, dashboard

### Setup
- [x] Create repo structure (`backend/`, `.github/workflows/`)
- [x] Add `.env.example`, `.gitignore`, MIT `LICENSE`, basic `README.md`
- [x] Local Postgres + `pgvector` in Docker
- [ ] Create Supabase project and point `DATABASE_URL` at it (the migration enables `pgvector`)
- [x] Backend skeleton: FastAPI app, config, DB session, health endpoint
- [x] Frontend skeleton: Next.js + TypeScript + Tailwind
- [x] CI workflow, backend: ruff, mypy, pytest
- [x] CI workflow, frontend: lint + typecheck

### Data
- [x] Tables: `sources`, `articles`, `categories`, `article_categories`, `llm_calls`
- [x] Unique constraint on canonical URL hash (no duplicate articles)

### Fetching
- [x] RSS fetcher (`feedparser`) with timeout, User-Agent, rate limit
- [x] Seed sources (ESPN, TechCrunch, The Verge, Ars Technica, BBC, Kathmandu Post, MIT Tech Review…)
- [x] Extract article text (readability) when the feed only has a snippet

### Custom categories
- [x] `categories` table: name, slug, description, keywords, icon, color, sort order, enabled
- [x] Seed defaults: AI, Tech, Sports, World, Business, Science, Nepal, Other
- [x] API: create / list / update / delete / reorder categories
- [x] Optional: link sources to categories (source hint)
- [x] Category manager page in the frontend

### AI: summarize + categorize
- [x] LLM provider interface (NVIDIA primary, then Gemini, then Groq)
- [x] Prompt: headline + 2–3 line intro + categories (from the live category list) + tags, as JSON
- [x] Pydantic validation + retry on bad output
- [x] Multi-category support; "Other" when nothing fits
- [x] Cache: skip articles already summarized (content hash)
- [x] "Re-sort recent articles" action when categories change
- [x] Log every LLM call to `llm_calls`

### Dashboard
- [x] Tabs from the user's categories (in their order)
- [x] News card: headline, intro, source, time ago, link
- [x] "All" tab + simple search box
- [x] Mobile-friendly layout

✅ **Done when:** you create a category like "Cricket" and its tab fills with summarized, matching news.

---

## Phase 2 — Smart feed
Features: duplicate merging (#3), ranking for you (#4)

- [x] Embedding provider interface (NVIDIA / Gemini / local)
- [x] Embed each article (title + summary) into pgvector
- [x] Clustering: group articles about the same event (cosine similarity threshold, time window)
- [x] `stories` table; story card shows "covered by N sources" + source list
- [x] LLM writes one merged summary per story
- [x] 👍/👎 feedback API + buttons
- [x] Interest profile from rated stories (centroid, computed while reading)
- [x] Ranking score = interest match + recency + coverage count + source weight
- [x] "Top 5 for you" section
- [ ] Tune threshold with a small labelled set of duplicate / non-duplicate pairs (local model: 0.80; Gemini: 0.89; NVIDIA: run `python -m evals.run_cluster_eval`; its endpoint was down on 22 December)

✅ **Done when:** no repeated stories, and the feed reorders after you rate stories.

---

## Phase 3 — Alerts, digest, free hosting
Features: watchlist + smart alerts (#5), Telegram digest (#6), free hosting (#7)

- [ ] Create Telegram bot; store token + chat ID as secrets (code is ready)
- [x] Daily digest: top 10 stories, grouped by category (07:00 Nepal time)
- [x] `watchlist` table + watchlist page (topics, people, teams, companies)
- [x] Match new stories against the watchlist (whole words in headlines and tags + embeddings for topics)
- [x] LLM importance check before sending an alert; dedupe alerts per story
- [x] GitHub Actions: `pipeline.yml` (every 2–3 h), `digest.yml` (daily)
- [x] Require a token on API endpoints that change data or use LLM quota and put the frontend behind a login (before deploying)
- [ ] Deploy frontend to Vercel, API to Render (config and guide are ready)
- [x] Health check + failure notification (Telegram message on pipeline error)

✅ **Done when:** it runs by itself for free, and you get the morning digest and alerts on your phone.

---

## Phase 4 — Chat with your news
Features: RAG chat (#8), hybrid search + reranker (#9)

- [x] Chunk articles; embed chunks into `article_chunks` (pgvector)
- [x] Basic RAG: question → vector search → LLM answer with citations
- [x] Filters: date range, category
- [x] Keyword search with Postgres full-text search (`tsvector`)
- [x] Hybrid merge (Reciprocal Rank Fusion)
- [x] Cross-encoder reranker on top-k candidates
- [x] Eval set: ~50 questions with expected source articles
- [x] Measure Recall@5 / MRR: vector-only vs hybrid vs hybrid + rerank; record results in README
- [x] Chat page with streamed answers and clickable sources
- [x] Prompt-injection guard: article chunks wrapped as untrusted data

✅ **Done when:** "What happened in AI this week?" gets a correct, cited answer, and you have before/after numbers.

---

## Phase 5 — Advanced AI
Features: story timelines (#10), multi-agent pipeline (#11), MCP server (#12)

### Timelines
- [x] Link stories across days (embedding similarity + shared entities)
- [x] `story_threads` table
- [x] LLM writes timeline entries ("Day 1 → Day 3 → Day 5")
- [x] Timeline view on the story page
- [x] Tune the thread threshold (`python -m evals.run_thread_eval`; local 0.60, Gemini 0.80, NVIDIA estimated)
- [x] Linking rule checked on real data: chapters at least 12 hours apart, two shared tags or a clearly closer match (13 threads, 12 real sagas)

### Multi-agent pipeline (LangGraph)
Runs next to the linear pipeline; cron keeps the linear one until the checker proves itself (README).

- [x] Agents: Collector → Summarizer → Checker (validates summary vs source) → Categorizer → Ranker
- [x] Orchestrator graph with retries and per-agent logging
- [x] Compare against the Phase 1–4 pipeline (quality, cost, time)

### MCP server
- [x] Tools: `get_top_news(category, limit)`, `search_news(query)`, `ask_news(question)`, `get_story_timeline(story_id)`, `list_categories()`
- [x] Read-only by default; auth token for remote use (sends `API_TOKEN` to a hosted API)
- [x] Add Claude Desktop setup instructions
- [ ] Test with Claude Desktop (tools are tested against a mocked API; needs a real run)

### Wrap-up
- [x] README: architecture diagram, eval numbers, cost per day
- [ ] README: screenshots and demo GIF
- [ ] Short demo video
- [x] Credit auto-news in README

✅ **Done when:** you ask Claude "what's new in tech today?" and it answers using your own news system.

---

## Later (after feature 12)
- [ ] Fine-tuned small summarization model (LoRA)
- [ ] Prompt-injection red-team test set
- [ ] Summary cases built to provoke invented facts, for a fair verdict on the checker
- [ ] Quality evals + observability dashboard (Langfuse)
