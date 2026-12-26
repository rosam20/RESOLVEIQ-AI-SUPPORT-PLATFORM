# ResolveIQ — Unified AI Customer Support & Agentic Resolution Platform

A single, production-style **Python Full Stack + Gen AI + Agentic AI** flagship project combining the best of **ResolveIQ** and **ai-support-agent (Cartly)** into one cohesive, fast, end-to-end platform.

Built with **Django REST Framework · React 18 · Vite · JWT · Hybrid RAG · Tool-Calling AI Agent · Human-in-the-Loop Approvals · Evaluation Suite**.

> **Example end-to-end flow**
> *"My order 1023 arrived damaged, I want a refund."*
> → AI calls `get_order("1023")` → calls `search_policy("damaged item refund")` → calls `request_refund("1023", "damaged")` → server-side Python rules compute **₹2,548.00** (including ₹49 shipping) → saved as **PENDING_APPROVAL** → Admin reviews citations & approves!

---

## How the Two Original Projects Were Combined

| Capability | Original `ResolveIQ` | Original `ai-support-agent` | **Unified `ResolveIQ`** |
|---|---|---|---|
| **UI / Design** | Dark-sidebar SaaS dashboard, Tickets, KB, Approvals, Logs | 3-column Chat studio, Orders panel, Trace viewer, Admin tabs | Unified dark-sidebar SaaS platform with lazy-loaded routes & Chat Studio |
| **Authentication** | JWT (SimpleJWT + auto-refresh) | Token auth + login throttling | **JWT + auto-refresh + login/chat throttling + user registration** |
| **Store / Orders** | None | `Product`, `Order`, `OrderItem` (8 demo orders) | Full `store` app with customer isolation & staff order overview |
| **Tickets & Triage** | Ticket CRUD + category/priority/sentiment classification | Simple `OPEN`/`RESOLVED` tickets | Unified `Ticket` with order link, triage classifier, `ask-ai`, & resolution |
| **Human Approvals** | Escalation `Approval` queue | Financial `RefundRequest` queue | **Both queues**: deterministic refund approvals + ticket escalation approvals |
| **RAG Engine** | UI-managed `KnowledgeDocument` + basic TF-IDF | Markdown policies + hashed IDF numpy index | **Unified Hybrid RAG** indexing both Markdown files & live UI-managed KB docs |
| **AI Agent** | Linear 4-step pipeline | 5-tool plain-Python ReAct loop | **6-tool plain-Python ReAct loop** + auto fallback hand-off |
| **LLM Providers** | OpenAI-compatible (`LLM_BASE_URL`) | `mock`, `openai`, `anthropic` | **`mock`, `openai` (incl. Groq/Ollama/etc.), and `anthropic`** |
| **Observability** | Simple `AgentLog` list | Rich step trace & transcripts | Unified `AgentLog` + Conversation Transcripts + Latency/Tool Telemetry |
| **Evaluation & Tests** | 4 tests | 70+ tests + 28 eval scenarios | Automated tests across rules, RAG, agent, API, security + **31-scenario `run_eval`** |

---

## Quick Start (Zero API Keys Required)

**Requirements:** Python 3.10+, Node.js 18+, npm. Default database is **SQLite (WAL mode)** and default LLM is **`mock`** (offline deterministic tool-calling agent).

### 1. Backend (Terminal 1)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env      # macOS/Linux: cp .env.example .env
python manage.py migrate
python manage.py seed_demo  # seeds users, products, orders, tickets, KB doc & RAG index
python manage.py runserver  # http://127.0.0.1:8000
```

### 2. Frontend (Terminal 2)

```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173
```

Open **http://localhost:5173** and click any quick-login button!

---

## Demo Accounts

| Username | Password | Role | What it demonstrates |
|---|---|---|---|
| `asha` | `demo1234` | Customer | 6 orders (`1023`–`1028`) covering every policy case |
| `ravi` | `demo1234` | Customer 2 | Proves strict customer data isolation (`2001`, `2002`) |
| `staff` | `admin1234` | Staff | Knowledge base CRUD, tickets, escalation & refund approvals |
| `admin` | `admin1234` | Superuser | Full operations, telemetry, tool latency, transcripts |

---

## 2-Minute Guided Demo

1. Sign in as **Asha** → open **AI Assistant** → click *"My order 1023 arrived damaged, I want a refund"*.
2. Expand **How I got this answer** to inspect the tool trace and policy citations.
3. Try *"Refund order 2001, it is damaged"* (Ravi's order) — watch customer isolation refuse it cleanly.
4. Try *"My payment was deducted but subscription is still inactive"* — triggers `classify_issue` + `search_policy` + high-priority ticket + escalation approval!
5. Sign out → sign in as **Admin** → approve the refund in **Refund Queue**, approve the escalation in **Escalation Approvals**, inspect the full JSON trace in **Agent Logs & Traces**, and add a live document in **Knowledge Base**!

---

## Testing & Evaluation

```bash
cd backend
python manage.py test support          # Unit, RAG, agent, security, API, and command tests
python manage.py run_eval              # 31 end-to-end conversation scenarios
python manage.py run_eval --verbose    # Print replies for every scenario
```

---

## Documentation Index

- [Architecture & Database Design](docs/ARCHITECTURE.md)
- [AI Agent Loop & Hybrid RAG Deep Dive](docs/AI_AGENT_AND_RAG.md)
- [Complete REST API Reference](docs/API_REFERENCE.md)
- [Setup, Real LLMs, MySQL & Deployment](docs/SETUP_AND_DEPLOYMENT.md)
- [Interview Pitch & Q&A Guide](docs/INTERVIEW_GUIDE.md)
