# Interview Pitch & Q&A Guide

## 30-Second Elevator Pitch

> "I built **ResolveIQ**, an end-to-end AI customer support and resolution platform using Django REST Framework, React, JWT auth, Hybrid RAG, and a custom tool-calling AI agent. Customers can chat naturally to track orders, ask policy or subscription questions, and request refunds. The core engineering design is **AI safety in code, not just prompts**: the LLM can never access another user's records because tools derive identity strictly from the server request, refund eligibility and amounts are computed by deterministic Python rules inside database transactions, and both financial refunds and high-priority escalations require human-in-the-loop approval. The platform also includes live Knowledge Base ingestion into the RAG index, full tool-call observability traces, and a 31-scenario automated evaluation suite."

## High-Probability Technical Questions

### 1. Why did you write the agent loop in plain Python instead of LangChain/LangGraph?
Writing the ReAct loop directly (~160 lines in `agent/runner.py`) makes every step transparent, easy to debug, fast to start, and free of abstraction bloat. I control argument validation, max steps, context truncation, latency tracking, and automatic fallback ticket creation directly.

### 2. Why doesn't the LLM calculate the refund amount?
LLMs are probabilistic and vulnerable to prompt injection or arithmetic mistakes. Financial rules belong in deterministic, unit-tested Python (`support/refund_rules.py`). The model only proposes `(order_number, reason_category, optional skus)`.

### 3. How do you prevent prompt injection from leaking another customer's order?
Access control is enforced in the database query, not in the system prompt. None of the tools accept a `user_id` parameter; `ToolContext.user` is injected by Django after JWT verification, and every lookup filters by `customer=ctx.user`.

### 4. How does your Hybrid RAG pipeline stay fast and up to date?
Policy chunks from both Markdown files and UI-managed `KnowledgeDocument` rows are hashed (SHA-256) so re-ingestion skips unchanged chunks. Vectors are stored in SQLite/MySQL and loaded into a cached, normalized NumPy matrix with smoothed IDF weighting — so searches execute in under a millisecond with automatic invalidation whenever staff edits a document.

### 5. What happens if the LLM API goes down or gets stuck in a loop?
`AGENT_MAX_STEPS` caps execution at 6 iterations, and any `LLMError` or unexpected exception triggers `_handoff()`, which automatically creates a support ticket with the customer's message and responds politely without leaking stack traces.

### 6. How would you scale this to production traffic?
Move LLM execution to Celery/Redis workers with SSE/WebSocket streaming, migrate SQLite to PostgreSQL/MySQL with pgvector or Qdrant for large document corpora, use dense semantic embeddings (`EMBEDDING_BACKEND=openai`), and add structured monitoring (OpenTelemetry/Sentry).
