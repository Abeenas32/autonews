# News Agent

A personal AI news aggregator. It collects news from RSS feeds, writes a headline and a 2–3 line intro for each story with an LLM, and sorts stories into categories **you** define.

**Status:** Phase 1. The pipeline, API and dashboard are in place. See [TASKS.md](TASKS.md) for the roadmap and [ARCH.md](ARCH.md) for the design.

## Run it locally

You need Python 3.11+, Node 22+, Docker, and an API key for at least one of NVIDIA, Gemini or Groq.

```bash
cp .env.example backend/.env        # then add your key(s)
docker compose up -d --wait         # Postgres + pgvector on port 5433

cd backend
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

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

There is no login yet, so keep the API and the dashboard on your own machine.

## Checks

```bash
cd backend
ruff check . && ruff format --check . && mypy app evals
pytest                              # needs the Docker database; no API keys
python -m evals.run_summary_eval    # real LLM calls, uses quota

cd ../frontend
npm run lint && npm run typecheck && npm test && npm run build
```

## Using Supabase

Set `DATABASE_URL` in `backend/.env` to the **session pooler** connection string from the Supabase dashboard, then run `alembic upgrade head` and `python -m app.seed`.

## Credits

Inspired by [finaldie/auto-news](https://github.com/finaldie/auto-news) (MIT). This is an independent rebuild with its own architecture.

## License

[MIT](LICENSE)
