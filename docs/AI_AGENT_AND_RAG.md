# AI Agent Loop & Hybrid RAG Deep Dive

## 1. Plain-Python ReAct Agent (`agent/runner.py`)

Instead of hiding control flow behind a heavy framework, ResolveIQ implements an explicit, inspectable tool-calling loop:

1. Build system prompt with current date and customer name (`agent/prompts.py`).
2. Trim recent conversation history (`AGENT_HISTORY_MESSAGES`, default `10`) ensuring the sequence starts with a `user` turn.
3. Call `llm.chat(system, messages, tools)`.
4. If the LLM returns tool calls (capped at `4` per step), validate arguments strictly against JSON Schema (`_clean_args`), execute each tool inside `ToolContext(user, conversation, ticket)`, record step latency & result, and feed truncated JSON back to the LLM.
5. Repeat up to `AGENT_MAX_STEPS` (default `6`).
6. If the LLM returns plain text, collect deduplicated policy citations and return `AgentResult`.
7. On **any** failure (API timeout, invalid key, empty reply, step limit exceeded), trigger `_handoff()`: automatically create a support ticket and return a polite, honest apology.

## 2. The 6 Agent Tools (`agent/tools.py`)

| Tool | Purpose | Safety Check |
|---|---|---|
| `list_my_orders` | List up to 10 recent orders | Filtered strictly by `customer=ctx.user` |
| `get_order` | Inspect status, tracking, items, existing refunds | Uses `services.get_user_order(ctx.user, order_number)` |
| `search_policy` | Query Hybrid RAG knowledge base | Returns top-k scored chunks + origin (`file` / `database`) |
| `classify_issue` | Predict category, sentiment, and priority | Pure deterministic keyword scorer |
| `request_refund` | Propose a refund request | Eligibility & amount decided strictly by `refund_rules.py` |
| `create_ticket` | Escalate to human support | High-priority tickets also queue an `Approval` record |

## 3. Unified Hybrid RAG (`agent/rag.py` & `agent/embeddings.py`)

ResolveIQ indexes **two knowledge sources** into a single `PolicyChunk` table:

1. **Markdown Policy Files** (`backend/knowledge/policies/*.md`): Refund, Shipping, Cancellation, Warranty, Contact & Escalation, Subscription, and Account Access policies.
2. **UI-Managed Documents** (`KnowledgeDocument` model): Created, updated, or deleted live by staff on the **Knowledge Base** page — synced immediately via `sync_knowledge_document()` and `remove_knowledge_document()`.

### Embedding Backends

- **`hash` (default, zero-key):** 32,768-dim sparse signed hashing vector with phrase collapsing (e.g. `"money back"` → `"refund"`), synonym mapping (`"cracked"` → `"damaged"`), stemming, unigrams + bigrams, field-weighted headings (`3×`), and smoothed **IDF** weighting applied at index-load time.
- **`openai`:** Dense semantic embeddings via `text-embedding-3-small` (or any OpenAI-compatible embeddings endpoint).

### Why Sparse Encoding?

Vectors from `HashEmbedder` are stored sparsely as `{"i": [indices], "v": [values]}`, keeping SQLite/MySQL storage tiny while allowing fast reconstruction into a normalized `float32` matrix in RAM.

## 4. Deterministic Refund Engine (`support/refund_rules.py`)

| Rule | Outcome |
|---|---|
| Order not `DELIVERED` | Ineligible |
| Reason = `other` | Ineligible + `needs_human_review=True` |
| Change of mind > 14 days from delivery | Ineligible |
| Seller fault (damaged/defective/wrong/not as described) > 30 days | Ineligible |
| Item already in `PENDING_APPROVAL` or `APPROVED` refund | Blocked (prevents double refunds) |
| Final-sale item (`is_returnable=False`) + change of mind | Excluded (eligible for fault reasons) |
| Seller fault covering ALL items in order | Includes shipping fee refund |
| All eligible requests | Created as `PENDING_APPROVAL` (never auto-approved) |

## 5. Multi-Provider LLM Adapters (`agent/llm.py`)

- `LLM_PROVIDER=mock`: Offline deterministic agent (`agent/mock_llm.py`).
- `LLM_PROVIDER=openai`: OpenAI **or** any OpenAI-compatible provider (set `OPENAI_BASE_URL` / `LLM_BASE_URL` for Groq, Ollama, Together, DeepSeek, etc.).
- `LLM_PROVIDER=anthropic`: Anthropic Claude models.
