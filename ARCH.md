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
        R[Rank + alerts]
    end

    DB[(Supabase Postgres<br/>+ pgvector + FTS)]

    subgraph Serving
        API[FastAPI]
        WEB[Next.js dashboard]
        TG[Telegram bot]
        MCP[MCP server]
    end

    Sources --> F --> X --> S --> E --> C --> R
    S & E & C & R --> DB
    DB <--> API
    API <--> WEB
    R --> TG
    DB <--> MCP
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
| **Embedding provider layer** | Common interface; Gemini embeddings or local sentence-transformers. |
| **Clusterer** | Groups articles about the same event into `stories`; writes a merged summary. |
| **Ranker** | Scores stories per user interest profile, recency, coverage and source weight. |
| **Alerts + Digest** | Watchlist matching, LLM importance check, Telegram messages. |
| **RAG service** | Hybrid retrieval (vector + full-text), RRF fusion, cross-encoder rerank, cited answer. |
| **Timeline builder** | Links stories across days into threads; LLM writes timeline entries. |
| **API (FastAPI)** | REST endpoints for frontend and MCP server. |
| **Frontend (Next.js)** | Feed, category tabs, category manager, story page, chat, watchlist. Pages are rendered on the server and changes use server actions, so browsers never call the API and an API token stays secret. |
| **MCP server** | Exposes read-only news tools to AI assistants. |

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
| `articles` | id, source_id, url, url_hash (unique), title, raw_text, content_hash, headline, intro, tags[], published_at, fetched_at, summarized_hash, summary_attempts, last_error, story_id, embedding vector (last two from Phase 2) |
| `article_categories` | article_id, category_id, confidence |
| `stories` | id, title, merged_summary, first_seen, last_updated, coverage_count, centroid vector, thread_id |
| `article_chunks` | id, article_id, chunk_index, text, embedding vector, tsv tsvector |
| `story_threads` | id, title, timeline jsonb |
| `feedback` | id, story_id, rating (+1/−1), created_at |
| `user_profile` | id, interest_vector vector, updated_at |
| `watchlist` | id, term, kind (person/team/company/topic), embedding vector |
| `alerts` | id, watchlist_id, story_id, sent_at (unique per pair) |
| `llm_calls` | id, purpose, provider, model, tokens_in, tokens_out, cost_usd, latency_ms, ok, error, created_at |

Row-level security is enabled on every table without policies, because Supabase exposes the `public` schema over REST. The backend connects as table owner and is not restricted.

Indexes: HNSW on vector columns, GIN on `tsv`, unique on `url_hash` and `(watchlist_id, story_id)`.

## 4. Key flows

### 4.1 Ingestion pipeline (every 2–3 h)
1. Load enabled sources → fetch items → canonicalize URL → skip existing `url_hash`.
2. Extract text; when a feed has no dates or stamps many items with the same one, read the date from the article page; compute `content_hash`; skip if already summarized; reuse the summary of an article with the same hash. After 3 invalid LLM answers an article is given up; provider outages do not count.
3. Load enabled categories (name + description + keywords).
4. LLM: summarize + categorize → validate JSON → save; unknown category → `Other`.
5. Embed `headline + intro` → `articles.embedding`.
6. Cluster: nearest story within 48 h with similarity ≥ threshold → attach; else create a new story. Recompute merged summary when coverage grows.
7. Chunk + embed + `tsvector` for RAG.
8. Rank stories; check watchlist → alerts.

### 4.2 Custom categories
- Categories are rows, not code. The categorizer prompt is built from the current list each run.
- Adding/editing a category triggers **re-sort**: recent articles (e.g., last 7 days) are re-categorized so the new tab is filled immediately. Re-sorting sends saved headlines + intros in batches of 10 and runs inside the API process, one run at a time.
- Phase 2+: cheap pre-filter with embeddings (article vs category-description embedding); LLM only decides close calls.

### 4.3 Ranking
```
score = w1 · cos(story.centroid, user.interest_vector)
      + w2 · recency_decay(last_updated)
      + w3 · log(1 + coverage_count)
      + w4 · avg(source.weight)
```
`interest_vector` is updated from 👍/👎 feedback (positive centroid minus a share of the negative centroid). Cold start: equal weights over category embeddings the user enabled.

### 4.4 RAG chat
```mermaid
sequenceDiagram
    participant U as User
    participant API
    participant DB as Postgres
    participant RR as Reranker
    participant LLM
    U->>API: question (+ date/category filters)
    API->>DB: vector search (top 30)
    API->>DB: full-text search (top 30)
    API->>API: Reciprocal Rank Fusion
    API->>RR: rerank candidates → top 6
    API->>LLM: question + chunks (as untrusted data)
    LLM-->>API: answer with [n] citations
    API-->>U: streamed answer + source links
```

### 4.5 Alerts and digest
- After each run: watchlist terms matched by entity extraction + embedding similarity; LLM rates importance (1–5); send if ≥ threshold and not already sent for that story.
- Daily 07:00 Asia/Kathmandu (01:15 UTC): top 10 ranked stories grouped by category → Telegram.

### 4.6 Multi-agent pipeline (Phase 5)
LangGraph graph replacing the linear pipeline:
`Collector → Summarizer → Checker → Categorizer → Clusterer → Ranker`
- **Checker** verifies each summary claim against the source text; failed items go back to the Summarizer once, then are flagged.
- Each node logs inputs/outputs and cost; graph state is persisted so failed runs can resume.

### 4.7 MCP server (Phase 5)
Read-only tools over the API:
`list_categories`, `get_top_news(category, limit)`, `search_news(query, days)`, `ask_news(question)`, `get_story_timeline(story_id)`.
Runs locally over stdio for Claude Desktop; optional remote HTTP with a bearer token.

## 5. Deployment (zero cost)

| Piece | Where | Notes |
|---|---|---|
| Pipeline + digest | GitHub Actions cron | Public repo = free minutes |
| Database | Supabase free tier | Postgres + pgvector; prune raw text older than N days to stay under limits |
| API | Render / Railway free tier | Cold starts acceptable for personal use |
| Frontend | Vercel hobby | |
| LLM | NVIDIA free tier, Gemini and Groq as fallbacks | Cache aggressively; one call per article |
| Bot | Telegram | Free |

## 6. Cross-cutting concerns

- **Security:** article text is untrusted. It's wrapped in delimited blocks, the model is told to treat it as data, and outputs are schema-validated; no tool execution is driven by article content. Secrets only in env/GitHub secrets.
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
| Provider interfaces for LLM/embeddings | Swap models freely; fallback on rate limits; compare cost/quality. |
| Hybrid search + reranker | Names and exact terms (players, products) need keyword search; semantics need vectors. |
