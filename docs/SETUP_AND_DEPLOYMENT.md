# Setup, Real LLMs, MySQL & Production Deployment

## 1. Local Setup (Windows / macOS / Linux)

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate         # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env         # macOS/Linux: cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

```bash
# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173`. Vite proxies `/api/*` directly to `http://127.0.0.1:8000`, so CORS works seamlessly in development.

## 2. Connecting a Live LLM

Install optional SDKs first:
```bash
pip install -r requirements-llm.txt
```

### Option A: OpenAI
```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

### Option B: Groq / Ollama / Any OpenAI-Compatible Provider
```env
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.groq.com/openai/v1
OPENAI_API_KEY=gsk_...
OPENAI_MODEL=llama-3.3-70b-versatile
```

### Option C: Anthropic Claude
```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-3-5-sonnet-latest
```

### Semantic Embeddings (Optional)
```env
EMBEDDING_BACKEND=openai
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
RAG_MIN_SCORE=0.25
```
Then run:
```bash
python manage.py ingest_policies
python manage.py run_eval --verbose
```

## 3. Switching to MySQL

```bash
pip install -r requirements-mysql.txt
```
Create the database:
```sql
CREATE DATABASE resolveiq CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
Set in `backend/.env`:
```env
DB_ENGINE=mysql
DB_NAME=resolveiq
DB_USER=root
DB_PASSWORD=yourpassword
DB_HOST=127.0.0.1
DB_PORT=3306
```
Then run `python manage.py migrate` and `python manage.py seed_demo`.

## 4. Production Hardening Checklist

- Set `DJANGO_DEBUG=False` and a strong random `DJANGO_SECRET_KEY`
- Configure exact `DJANGO_ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`
- Serve frontend build (`npm run build` → `dist/`) behind CDN/Nginx
- Run backend with Gunicorn/Uvicorn + PostgreSQL or MySQL + HTTPS
- Move LLM calls to a background queue (Celery/Redis) for high traffic
- Tune rate limits (`CHAT_RATE_LIMIT`, `LOGIN_RATE_LIMIT`) and add error monitoring (e.g., Sentry)
