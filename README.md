# News Agent

A personal AI news aggregator. It collects news from RSS feeds, writes a headline and a 2–3 line intro for each story with an LLM, and sorts stories into categories **you** define. Reports about the same event become one story, your ratings reorder the feed, Telegram brings a morning digest and alerts, and you can ask questions and get answers with sources.

**Status:** Phases 1–4 are built. Timelines, agents and the MCP server come next. See [TASKS.md](TASKS.md) for the roadmap and [ARCH.md](ARCH.md) for the design.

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

Make your own category under **Edit categories**, or through the API. Recent articles are re-sorted in the background:

```bash
curl -X POST http://127.0.0.1:8000/categories -H "Content-Type: application/json" \
  -d '{"name": "Cricket", "description": "Cricket matches, players and tournaments"}'
curl "http://127.0.0.1:8000/articles?category=cricket"
```

Without login settings the dashboard is open to anyone who can reach it, so keep this setup on your own machine. To put it online for free, follow [docs/DEPLOY.md](docs/DEPLOY.md).

## Checks

```bash
cd backend
ruff check . && ruff format --check . && mypy app evals
pytest                              # needs the Docker database; no API keys
python -m evals.run_summary_eval    # real LLM calls, uses quota
python -m evals.run_cluster_eval    # embedding calls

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

To repeat the search eval, see the top of `backend/evals/run_rag_eval.py`. The article texts are not in this repository because they belong to their publishers.

## Credits

Inspired by [finaldie/auto-news](https://github.com/finaldie/auto-news) (MIT). This is an independent rebuild with its own architecture.

## License

[MIT](LICENSE)
