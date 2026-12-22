# Deploy for free

Order matters: database, Telegram, scheduled jobs, API, dashboard. Every service used here has a free plan.

## 1. Database: Supabase

1. Create a project at [supabase.com](https://supabase.com).
2. Under **Connect**, copy the **session pooler** URL. The direct URL uses IPv6, which GitHub Actions cannot reach.
3. Create the tables and the default sources from your computer:

   ```bash
   cd backend
   DATABASE_URL="<session pooler URL>" alembic upgrade head
   DATABASE_URL="<session pooler URL>" python -m app.seed
   ```

Free projects pause after a week without activity and hold 500 MB. The pipeline keeps the project active. It also removes article texts after 30 days and search data after 60 (`RAW_TEXT_DAYS`, `CHUNK_DAYS`, `VECTOR_DAYS`).

## 2. Login: Supabase Auth

1. Under **Authentication → Users**, add one user with your email and a strong password.
2. Under **Authentication → Sign In / Providers**, switch off **Allow new users to sign up**.
3. Under **Project Settings → API Keys**, copy the project URL and the **publishable** key. Never use the secret key here.

## 3. Telegram

1. Message [@BotFather](https://t.me/BotFather), send `/newbot`, and keep the token.
2. Send your new bot any message. Bots cannot write to you first.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `message.chat.id`.
4. Put both values in `backend/.env` and test: `python -m app.pipeline.run_digest --force`

## 4. Scheduled jobs: GitHub Actions

Under **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
|---|---|---|
| Secret | `DATABASE_URL` | session pooler URL |
| Secret | `NVIDIA_API_KEY` | for summaries and chat |
| Secret | `GEMINI_API_KEY` | for embeddings, and a fallback for summaries and chat |
| Secret | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | from step 3 |
| Variable | `PIPELINE_ENABLED` | `true` |

`GROQ_API_KEY` is an optional extra fallback.

Gemini's free tier embeds 1,000 texts a day; an article needs about 5. When the limit is reached, the run reports a failure, the next runs continue after the reset, and chat searches by keywords only. To use another provider, change `EMBEDDING_PROVIDER` in both `pipeline.yml` and `render.yaml`, then run `python -m app.pipeline.reembed`.

Start **Actions → Pipeline → Run workflow** once by hand. It then runs every 3 hours, and the digest goes out at 07:00 Nepal time. GitHub can start scheduled jobs late, and it switches them off in public repositories after 60 days without activity; it emails you first.

## 5. API: Render

1. Choose **New → Blueprint** and select this repository. Render reads `render.yaml`.
2. Enter `DATABASE_URL`, `NVIDIA_API_KEY` and `GEMINI_API_KEY` when asked.
3. Copy the generated `API_TOKEN` from the service's **Environment** page.

Check that the API is closed: `curl https://<name>.onrender.com/stories` must answer `401`.

The free service sleeps after 15 minutes without requests and then needs about a minute to start. It has only 0.1 CPU, so `render.yaml` switches the reranker off.

## 6. Dashboard: Vercel

Import the repository, set **Root Directory** to `frontend`, and add:

| Name | Value |
|---|---|
| `API_URL` | `https://<name>.onrender.com` |
| `API_TOKEN` | from step 5 |
| `SUPABASE_URL` | project URL |
| `SUPABASE_PUBLISHABLE_KEY` | publishable key |
| `ALLOWED_EMAIL` | your email |
| `NEWS_TIME_ZONE` | `Asia/Kathmandu` |

Open the site in a private window. You must land on the login page. If a login variable is missing, the site answers "Login is not set up" instead of showing your news.

## 7. Claude Desktop (optional)

The MCP server runs on your computer and reads the hosted API. Use the Claude Desktop config in the [README](../README.md#use-it-from-claude), with these values in `env`:

| Name | Value |
|---|---|
| `MCP_API_URL` | `https://<name>.onrender.com` |
| `API_TOKEN` | from step 5 |

The first question after a quiet hour can take a minute while Render wakes the API.
