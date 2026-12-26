# Architecture & System Design

ResolveIQ follows a clean 3-tier modular monolith architecture with strict separation between **presentation**, **API/business rules**, **agent orchestration**, and **storage**.

## High-Level Request Flow

```mermaid
flowchart TD
    UI["React 18 + Vite Frontend (Lazy-Loaded Routes)"] -->|JWT Bearer / JSON| API["Django REST Framework API"]
    API --> AUTH["SimpleJWT + Scoped Rate Throttling"]
    API --> STORE["store app (Products, Orders, Items)"]
    API --> SUPPORT["support app (Tickets, Refunds, Approvals, KB, Logs)"]
    SUPPORT --> RULES["refund_rules.py (Deterministic Python Policy Engine)"]
    SUPPORT --> CLF["classifier.py (Category, Priority, Sentiment)"]
    SUPPORT --> AGENT["agent/runner.py (Plain Python ReAct Loop)"]
    AGENT --> LLM["agent/llm.py (mock | openai/Groq/Ollama | anthropic)"]
    AGENT --> TOOLS["agent/tools.py (6 Customer-Isolated Tools)"]
    TOOLS --> RAG["agent/rag.py (Hybrid RAG + Numpy Cache)"]
    RAG --> FILES["knowledge/policies/*.md"]
    RAG --> DBDOCS["KnowledgeDocument table"]
    STORE --> DB[("SQLite (WAL) / MySQL")]
    SUPPORT --> DB
    RAG --> DB
```

## Django App Layout

| App | Responsibility | Key Files |
|---|---|---|
| `config/` | Environment-driven settings, JWT, CORS, SQLite/MySQL switch, URL root | `settings.py`, `urls.py` |
| `store/` | E-commerce domain: `Product`, `Order`, `OrderItem`, demo seeding | `models.py`, `demo_data.py`, `views.py` |
| `support/` | Customer & staff workflows: `Conversation`, `Message`, `Ticket`, `Approval`, `RefundRequest`, `KnowledgeDocument`, `AgentLog` | `models.py`, `refund_rules.py`, `classifier.py`, `services.py`, `views.py`, `admin_views.py` |
| `agent/` | AI runtime: embeddings, Hybrid RAG, LLM adapters, 6 tools, ReAct loop, eval suite | `embeddings.py`, `rag.py`, `llm.py`, `mock_llm.py`, `tools.py`, `runner.py`, `eval_cases.py` |

## Security Boundaries (Enforced in Code, Not Just Prompts)

1. **Zero LLM-controlled identity:** Tools receive `ctx.user` from Django authentication; no tool schema exposes a `user_id` or `customer` argument.
2. **Row-level DB isolation:** Every customer query filters by `user=request.user` or `customer=request.user`. Cross-account order/ticket access returns not found / `404`.
3. **Zero LLM-controlled money:** Refund eligibility and exact amounts are computed solely in `support/refund_rules.py` inside a `transaction.atomic()` block with `select_for_update()`.
4. **Mandatory human approval:** Refunds always begin as `PENDING_APPROVAL`; high-priority escalations create `pending` `Approval` records.
5. **Input & output guardrails:** Message length limits, scoped rate limits (`chat`, `login`), strict JSON tool argument validation, and tool output truncation (`6000` chars).

## Performance Optimizations Built In

- **In-process numpy RAG index cache** with thread-safe lock and DB timestamp/count stamp invalidation (sub-millisecond vector search).
- **Incremental SHA-256 ingestion** skips unchanged policy sections when re-running `ingest_policies`.
- **SQLite WAL mode** (`journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`) for fast concurrent reads & writes.
- **Zero N+1 queries:** consistent use of `select_related()` and `prefetch_related()` across all list and detail views.
- **LLM calls outside DB transactions** so slow external model responses never hold database locks.
- **Bulk log inserts** (`AgentLog.objects.bulk_create()`) at the end of every agent turn.
- **Frontend code splitting:** `React.lazy()` + `Suspense` per route + manual Vite vendor/icon chunks + native `fetch` (no heavy `axios` bundle).
