# REST API Reference

Base URL: `http://127.0.0.1:8000/api`  
Auth header (all endpoints except login/register/refresh): `Authorization: Bearer <access_token>`

## Authentication

| Method | Path | Access | Description |
|---|---|---|---|
| `POST` | `/auth/login/` | Public | Body: `{username, password}` (accepts email too). Returns `{access, refresh, user}` |
| `POST` | `/auth/register/` | Public | Body: `{username, password, email?, first_name?}`. Creates customer account + tokens |
| `POST` | `/auth/refresh/` | Public | Body: `{refresh}`. Returns new `{access}` token |
| `POST` | `/auth/logout/` | Auth | Blacklists optional `{refresh}` token |
| `GET` | `/auth/me/` (alias `/me/`) | Auth | Current user profile + runtime LLM/RAG provider info |

## Overview & Orders

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/dashboard/` | Auth | Role-scoped summary metrics, ticket status/category counts, KB chunk count |
| `GET` | `/orders/?status=` | Auth | Customer: own orders only. Staff: all orders |

## AI Chat Studio

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/conversations/` | Auth | List user's conversations with `message_count` |
| `POST` | `/conversations/` | Auth | Create a new conversation |
| `GET` | `/conversations/<id>/` | Auth | Load conversation messages with customer-safe traces & citations |
| `DELETE` | `/conversations/<id>/` | Auth | Delete own conversation |
| `POST` | `/conversations/<id>/messages/` | Auth | Body: `{content}`. Runs AI agent loop; returns messages, trace, created refund/ticket/approval |

## Tickets & Classification

| Method | Path | Access | Description |
|---|---|---|---|
| `GET/POST` | `/tickets/` | Auth | List (`?status=&category=`) or create (auto-classified on save) |
| `GET/PATCH/DELETE` | `/tickets/<id>/` | Auth | View/update ticket (customer isolated) |
| `POST` | `/tickets/<id>/classify/` | Auth | Re-run NLP triage classifier & log event |
| `POST` | `/tickets/<id>/ask-ai/` | Auth | Body: `{question?}`. Runs ReAct agent scoped to ticket; queues approval if high priority |
| `GET` | `/tickets/<id>/messages/` | Auth | Conversation messages tied to ticket |
| `POST` | `/tickets/<id>/resolve/` | Staff | Body: `{note?}`. Marks ticket resolved |

## Refunds & Escalation Approvals

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/refunds/` | Auth | Signed-in customer's refund requests |
| `GET` | `/admin/refunds/?status=` | Staff | Refund approval queue |
| `POST` | `/admin/refunds/<id>/decision/` | Staff | Body: `{decision: "approve"\|"reject", note}` (`note` required on reject) |
| `GET` | `/approvals/?status=` | Auth | Staff: all escalation approvals. Customer: own requests |
| `POST` | `/approvals/<id>/decision/` | Staff | Body: `{decision: "approve"\|"reject", note?}` |

## Knowledge Base (Hybrid RAG)

| Method | Path | Access | Description |
|---|---|---|---|
| `GET/POST` | `/documents/?q=` | Staff | List or create KB doc (auto-indexes into RAG immediately) |
| `GET/PUT/PATCH/DELETE` | `/documents/<id>/` | Staff | Manage KB doc (auto-syncs/removes RAG chunks) |
| `POST` | `/documents/reindex/` | Staff | Run incremental ingest across all files & DB docs |
| `GET` | `/documents/search/?q=` | Staff | Test live Hybrid RAG similarity search with scores |

## Observability & Admin Analytics

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/agent-logs/?kind=` | Auth | Audit trail (`tool`, `approval`, `fallback`, `error`) |
| `GET` | `/admin/conversations/` | Staff | All customer conversations with message & tool call counts |
| `GET` | `/admin/conversations/<id>/` | Staff | Full transcript with thought, arguments, and raw JSON tool results |
| `GET` | `/admin/stats/` | Staff | Telemetry: tool usage breakdown, fallbacks, errors, avg step latency |
