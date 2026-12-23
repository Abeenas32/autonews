# ARCH.md

Architecture of **News Agent**: a personal AI news aggregator with custom categories, story merging, personalized ranking, RAG chat and an MCP server. Runs on free tiers.

## 1. High-level overview

```mermaid
flowchart LR
    subgraph Sources
        RSS[RSS feeds]
        RD[Reddit]
        HN[Hacker News]
        YT[YouTube]
    end

    subgraph Pipeline["Pipeline (GitHub Actions cron)"]
        F[Fetch + dedupe URLs]
        X[Extract text]
        S[Summarize + categorize<br/>LLM]
        E[Embed<br/>embeddings]
        C[Cluster into stories]
        T[Link into timelines]
        R[Alerts + search index]
    end

    DB[(Supabase Postgres<br/>+ pgvector + FTS)]

    subgraph Serving
        API[FastAPI]
        WEB[Next.js dashboard]
        TG[Telegram bot]
        MCP[MCP server]
    end

    Sources --> F --> X --> S --> E --> C --> T --> R
    S & E & C & T & R --> DB
    DB <--> API
    API <--> WEB
    R --> TG
    API <--> MCP
    MCP <--> AI[Claude / AI assistants]
```

Two halves:
- **Pipeline (write path):** batch job on a schedule; does all expensive LLM/embedding work once per article.
- **Serving (read path):** FastAPI reads precomputed data; only chat (RAG) calls the LLM at request time.

## 2. Components

| Component | Responsibility |
|---|---|
| **Fetchers** | Pull items from RSS / Reddit / HN / YouTube; normalize to one `RawArticle` shape; canonicalize URL; skip known URL hashes. |
| **Extractor** | Get full article text when feeds only have snippets (readability); YouTube via transcript. |
| **Summarizer + Categorizer** | One LLM call per article → `{headline, intro, categories[], tags[]}` as validated JSON. Category list loaded live from DB. |
| **LLM provider layer** | Common interface; NVIDIA primary, then Gemini, then Groq; retries, timeouts, structured output, cost logging. |
| **Embedding provider layer** | Common interface; NVIDIA, Gemini or local. Vectors are cut to 768 values. One provider at a time, because vectors of different models cannot be compared; `reembed` switches. |
| **Clusterer** | Groups articles about the same event into `stories`; writes a merged summary. |
| **Ranker** | Scores stories by interest, recency, coverage and source weight, in SQL while reading. |
| **Alerts + Digest** | Watchlist matching, LLM importance check, Telegram messages. |
| **RAG service** | Question planning, hybrid retrieval (vector + full-text), RRF fusion, optional cross-encoder rerank, cited answer. |
| **Timeline builder** | Links stories across days into threads (story similarity + shared tags); LLM writes one sentence per chapter. |
| **API (FastAPI)** | REST endpoints for frontend and MCP server. |
| **Frontend (Next.js)** | Feed, category tabs, category manager, story page with timeline, chat, watchlist. A monochrome design system (tokens and utilities in `app/globals.css`) with CSS-only motion. Pages are rendered on the server and changes use server actions, so browsers never call the API and an API token stays secret. |
| **MCP server** | Exposes read-only news tools to AI assistants, over the API. |
| **Agent pipeline** | The same run as a LangGraph graph, with a fact check of every summary; runs next to the linear pipeline for comparison. |

## 3. Data model

```mermaid
erDiagram
    sources ||--o{ articles : publishes
    categories ||--o{ article_categories : tags
    articles ||--o{ article_categories : has
    articles ||--o{ article_chunks : split_into
    stories ||--o{ articles : groups
    story_threads ||--o{ stories : links
    stories ||--o{ feedback : rated_by
    watchlist ||--o{ alerts : triggers
    stories ||--o{ alerts : about
```

| Table | Key columns |
|---|---|
| `sources` | id, name, type (rss/reddit/hn/youtube), url, weight, default_category_id, enabled |
| `categories` | id, name, slug, description, keywords[], icon, color, sort_order, enabled, is_fallback (the one "Other" category) |
| `articles` | id, source_id, url, url_hash (unique), title, raw_text, content_hash, headline, intro, tags[], published_at, fetched_at, summarized_hash, summary_attempts, last_error, story_id, embedding halfvec(768), embedding_model, check_status (ok/flagged, agent pipeline only), check_note |
| `article_categories` | article_id, category_id, confidence |
| `stories` | id, title, summary, first_seen, last_updated, coverage_count (distinct sources), summarized_coverage, centroid halfvec, thread_id |
| `article_chunks` | id, article_id, chunk_index, text, embedding halfvec, tsv (generated) |
| `story_threads` | id, title, timeline jsonb (one `{story_id, text}` per chapter; dates come from the stories), timeline_story_count, updated_at |
| `feedback` | story_id (key: one rating per story), rating (+1/−1), created_at |
| `watchlist` | id, term, kind (person/team/company/topic), embedding halfvec (topics only), created_at |
| `alerts` | watchlist_id + story_id (key), importance, reason, notify, sent_at |
| `digests` | day (key), sent_at |
| `llm_calls` | id, purpose, provider, model, tokens_in, tokens_out, cost_usd, latency_ms, ok, error, created_at |

Row-level security is enabled on every table without policies, because Supabase exposes the `public` schema over REST. The backend connects as table owner and is not restricted.

Indexes: HNSW on chunk vectors, GIN on `tsv`, unique on `url_hash`. Story vectors need no index: clustering only compares stories of the last 48 hours. `halfvec` takes half the space of `vector`.

## 4. Key flows

### 4.1 Ingestion pipeline (every 2–3 h)
1. Load enabled sources → fetch items → canonicalize URL → skip existing `url_hash`.
2. Extract text; when a feed has no dates or stamps many items with the same one, read the date from the article page; compute `content_hash`; skip if already summarized; reuse the summary of an article with the same hash. After 3 invalid LLM answers an article is given up; provider outages do not count.
3. Load enabled categories (name + description + keywords).
4. LLM: summarize + categorize → validate JSON → save; unknown category → `Other`.
5. Embed `headline + intro` → `articles.embedding`.
6. Cluster, oldest article first: nearest story within 48 h with similarity ≥ threshold → attach; else create a new story. An article from a source the story already has must be closer. Rewrite the merged summary when a new source joins.
7. Link stories into threads and rewrite timelines that gained a chapter (4.6).
8. Check the watchlist → alerts.
9. Chunk + embed + `tsvector` for RAG.
10. Remove article texts after 30 days, chunks and article vectors after 60. Article rows stay, so nothing is fetched twice.

Each step finds its own unfinished work. After a failure the later steps still run, and the job ends with an error.

### 4.2 Custom categories
- Categories are rows, not code. The categorizer prompt is built from the current list each run.
- Adding/editing a category triggers **re-sort**: recent articles (e.g., last 7 days) are re-categorized so the new tab is filled immediately. Re-sorting sends saved headlines + intros in batches of 10 and runs inside the API process, one run at a time.
- Possible later: cheap pre-filter with embeddings (article vs category-description embedding); LLM only decides close calls.

### 4.3 Ranking
```
score = w1 · cos(story.centroid, interest_vector)
      + w2 · recency_decay(last_updated)
      + w3 · log(1 + coverage_count)
      + w4 · avg(source.weight)
```
`interest_vector` is the average of the 👍 stories minus a share of the 👎 stories. Postgres computes it and the score while reading, so a rating works at once and recency is never stale. Without ratings the interest part is 0. A disliked story also gets a fixed penalty.

The feed shows the top 5 first, then days, newest first, with the best stories first within each day.

### 4.4 RAG chat
```mermaid
sequenceDiagram
    participant U as User
    participant API
    participant DB as Postgres
    participant RR as Reranker
    participant LLM
    U->>API: question (+ date/category filters)
    API->>LLM: plan: search phrase, period, category, broad?
    API->>DB: vector search (top 30)
    API->>DB: full-text search (top 30)
    API->>API: Reciprocal Rank Fusion
    API->>RR: rerank 20 candidates → top 6
    API->>LLM: question + chunks (as untrusted data)
    LLM-->>API: answer with [n] citations
    API-->>U: streamed answer + source links
```

Broad questions ("what happened in AI this week?") name nothing to search for, so they use the top stories of that period and category instead. If embedding fails, search uses keywords alone. The answer is the only LLM output that is streamed as plain text; citations of sources that do not exist are removed on the way.

### 4.5 Alerts and digest
- After each run: watchlist terms are matched as whole words in headlines, summaries and tags; topics also match by embedding similarity. The LLM drops false matches and rates importance (1–5). Send if ≥ 3 (topics: 4) and nothing was sent for that story yet. Every verdict is saved, so no pair is judged twice.
- Daily 07:00 Asia/Kathmandu (01:15 UTC): top 10 ranked stories grouped by category → Telegram. The `digests` table prevents a second one on the same day.

### 4.6 Timelines
- Clustering asks "same event within 48 hours?". Threads ask "next chapter of the same saga within 14 days?". Each story without a thread looks back at its 3 nearest stories seen 12 hours to 14 days earlier (closer in time, a similar story is a duplicate the clustering missed, not a next chapter) by centroid similarity and joins one when `same_thread(similarity, shared_tags, threshold)` says so: similarity at or above the provider's threshold, and either two shared tags (people, teams, places; compared case- and hyphen-insensitively) or a similarity 0.1 above the threshold. One shared tag is often only the topic ("nfl"), and older articles have no tags at all.
- A thread whose story count grew gets a new timeline: one LLM call writes a title and one sentence per chapter. Unknown or repeated story ids in the answer are dropped. Dates come from the stories, never from the model.
- The API returns every story of the thread, oldest first. A chapter the timeline was not yet written for shows its summary.

### 4.7 Multi-agent pipeline
`python -m app.pipeline.run_agents` runs the pipeline as a LangGraph graph, next to the linear `run_pipeline` that cron uses:
`Collector → Summarizer → Clusterer → Ranker → Maintenance`, where the Summarizer runs a second graph per article:
`prepare → summarize → check → categorize`.
- **Checker** compares the summary with the article text (one LLM call). Unsupported claims go back to the summarizer once, named in the prompt as quotes, not instructions; if the rewrite still fails, or is invalid, the article is saved and flagged (`check_status`). A check that cannot run saves the summary unchecked.
- **Categorizer** adds no LLM call: the summary call already returns categories.
- **Ranker** handles alerts. Ranking itself stays in SQL while reading (4.3).
- Each node logs its time, LLM calls and tokens. There is no checkpointer: every step finds its own unfinished work in the database, so a failed run resumes by running again. A Postgres checkpointer would add psycopg next to asyncpg for nothing.
- Measured on the summary cases, the checker doubles calls and time; see README.

### 4.8 MCP server
Read-only tools over the API, so the MCP server needs no database access:
`list_categories`, `get_top_news(category, limit)`, `search_news(query, days)`, `ask_news(question)`, `get_story_timeline(story_id)`.
Built on the official `mcp` SDK (2.x, `MCPServer`). Runs locally over stdio for Claude Desktop, with `MCP_API_URL` and `API_TOKEN`. Tool results are compact text (headline, intro, link, age), so they cost the assistant little context. Errors become short messages without secrets.

## 5. Deployment (zero cost)

| Piece | Where | Notes |
|---|---|---|
| Pipeline + digest | GitHub Actions cron | Public repo = free minutes |
| Database | Supabase free tier | Postgres + pgvector; prune raw text older than N days to stay under limits |
| API | Render free tier | Sleeps after 15 minutes; 0.1 CPU, so the reranker is off there |
| Frontend | Vercel hobby | |
| Login | Supabase Auth | One allowed email |
| LLM | NVIDIA free tier, Gemini and Groq as fallbacks | Cache aggressively; one call per article |
| Bot | Telegram | Free |

## 6. Cross-cutting concerns

- **Security:** article text is untrusted. It's wrapped in delimited blocks, the model is told to treat it as data, and outputs are schema-validated; no tool execution is driven by article content. Secrets only in env/GitHub secrets. The API needs a bearer token and does not start in production without one. The dashboard checks the login in the proxy and again before every API request.
- **Cost control:** content-hash cache, batch embeddings, one LLM call per article, cluster summaries only regenerated on coverage change; all calls logged in `llm_calls`.
- **Reliability:** provider fallback, retries with backoff, idempotent pipeline steps, Telegram message on pipeline failure.
- **Observability:** `llm_calls` table + stats page (cost/day, latency, error rate); Langfuse later.
- **Evaluation:** `backend/evals/` holds duplicate-pair labels (clustering threshold), RAG question set (Recall@5, MRR) and summary checks; results recorded in README.

## 7. Design decisions

| Decision | Why |
|---|---|
| pgvector instead of Milvus | One database for data + vectors + full-text; free on Supabase; auto-news needs several extra services for Milvus. |
| Own Next.js dashboard instead of Notion | Full control of UX; shows frontend skills; no third-party dependency. |
| Categories stored as data | Users add categories without code changes; classifier adapts automatically. |
| Batch pipeline on cron | Free, simple, enough freshness for personal news. |
| Provider interfaces for LLM/embeddings | Swap models freely; compare cost/quality. Only LLMs fall back automatically. |
| Score computed while reading | No stale recency, no profile table, and ratings work at once; fast enough for thousands of stories. |
| Reranker as ONNX | PyTorch does not fit into 512 MB; ONNX peaks at about 280 MB with the whole API. |
| Hybrid search + reranker | Names and exact terms (players, products) need keyword search; semantics need vectors. |
| Threads by similarity + tags | One saga's chapters are less alike than reports of one event; shared names separate "same saga" from "same topic". |
| Agent pipeline next to the linear one | The fact check doubles LLM calls; it has to prove itself in evals before it replaces the cheaper path. |
| MCP over the API, not the database | One place for auth and queries; the MCP client needs no database credentials. |
| Monochrome UI, CSS-only motion | The user's category colors stay the only hues; no animation library keeps pages as server components. |
