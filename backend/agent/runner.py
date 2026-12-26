"""Explicit, auditable Python ReAct agent loop (no black-box framework).

Flow per customer turn:
  1. Send system prompt + trimmed history + tool schemas to LLM adapter
  2. Execute requested tools server-side with strict customer isolation
  3. Feed tool results back until a final plain-text response or AGENT_MAX_STEPS
  4. On any LLM/loop failure, automatically open a support ticket & respond safely
"""
import json
import logging
import time
from dataclasses import dataclass, field

from django.conf import settings

from . import tools as tool_registry
from .llm import LLMError, get_llm
from .prompts import build_system_prompt
from .tools import ToolContext

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS_PER_STEP = 4
TOOL_RESULT_CHAR_LIMIT = 6000


@dataclass
class StepRecord:
    step: int
    kind: str  # "tool" | "error" | "fallback"
    tool_name: str = ""
    thought: str = ""
    arguments: dict = field(default_factory=dict)
    result: dict = field(default_factory=dict)
    summary: str = ""
    latency_ms: int = 0


@dataclass
class AgentResult:
    reply: str
    citations: list
    steps: list
    provider: str
    refund_id: int | None = None
    ticket_id: int | None = None
    approval_id: int | None = None
    fallback_used: bool = False


def _trim_history(history):
    items = [{"role": role, "content": content} for role, content in history if content]
    while items and items[0]["role"] != "user":
        items.pop(0)
    return items


def _collect_citations(steps, limit=3):
    seen, citations = set(), []

    def add(source, heading):
        key = (source, heading)
        if key not in seen and len(citations) < limit:
            seen.add(key)
            citations.append({"source": source, "heading": heading})

    for step in steps:
        if step.tool_name == "request_refund":
            for ref in step.result.get("policy_basis", []):
                add(ref["source"], ref["heading"])
    for step in steps:
        if step.tool_name == "search_policy":
            for hit in step.result.get("results", [])[:2]:
                add(hit["source"], hit["heading"])
    return citations


def _handoff(ctx, steps, step_no, user_text, why):
    started = time.perf_counter()
    args = {
        "subject": "Automatic hand-off: assistant could not finish",
        "summary": f"Customer message: {user_text[:500]}\nReason: {why}",
        "priority": "normal",
    }
    result, summary = tool_registry.run_tool("create_ticket", args, ctx)
    steps.append(
        StepRecord(
            step=step_no,
            kind="fallback",
            tool_name="create_ticket",
            arguments=args,
            result=result,
            summary=summary,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
    )
    ticket_id = result.get("ticket_id")
    reply = (
        "I'm sorry, I wasn't able to finish that automatically. "
        + (f"I've created support ticket #{ticket_id} " if ticket_id else "Please contact support ")
        + "so a human agent can take over. They'll reply within one business day."
    )
    return reply, ticket_id


def run_agent(user, conversation, user_text, history, ticket=None):
    ctx = ToolContext(user=user, conversation=conversation, ticket=ticket)
    steps = []
    ticket_id = refund_id = approval_id = None
    provider = settings.LLM_PROVIDER
    messages = _trim_history(history) + [{"role": "user", "content": user_text}]
    system = build_system_prompt(user)
    specs = tool_registry.tool_specs()

    try:
        llm = get_llm()
        provider = llm.provider
        for step_no in range(1, settings.AGENT_MAX_STEPS + 1):
            started = time.perf_counter()
            response = llm.chat(system=system, messages=messages, tools=specs)
            llm_ms = int((time.perf_counter() - started) * 1000)

            if not response.tool_calls:
                reply = (response.text or "").strip()
                if not reply:
                    raise LLMError("The model returned an empty reply.")
                return _finish(reply, steps, provider, refund_id, ticket_id, approval_id, False)

            calls = response.tool_calls[:MAX_TOOL_CALLS_PER_STEP]
            messages.append(
                {
                    "role": "assistant",
                    "content": response.text or "",
                    "tool_calls": [{"id": c.id, "name": c.name, "args": c.args} for c in calls],
                }
            )
            for call in calls:
                started = time.perf_counter()
                result, summary = tool_registry.run_tool(call.name, call.args, ctx)
                tool_ms = int((time.perf_counter() - started) * 1000)
                steps.append(
                    StepRecord(
                        step=step_no,
                        kind="error" if "error" in result else "tool",
                        tool_name=call.name,
                        thought=response.text or "",
                        arguments=call.args if isinstance(call.args, dict) else {},
                        result=result,
                        summary=summary,
                        latency_ms=llm_ms + tool_ms,
                    )
                )
                llm_ms = 0
                if call.name == "request_refund" and result.get("refund_id"):
                    refund_id = result["refund_id"]
                if call.name == "create_ticket":
                    if result.get("ticket_id"):
                        ticket_id = result["ticket_id"]
                    if result.get("approval_id"):
                        approval_id = result["approval_id"]
                payload = json.dumps(result, default=str)
                if len(payload) > TOOL_RESULT_CHAR_LIMIT:
                    payload = payload[:TOOL_RESULT_CHAR_LIMIT] + "...(truncated)"
                messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name, "content": payload})

        why = f"Stopped after {settings.AGENT_MAX_STEPS} steps without a final answer."
        logger.warning(why)
    except LLMError as exc:
        why = f"LLM error: {exc}"
        logger.error(why)
    except Exception as exc:  # noqa: BLE001
        why = f"Unexpected error: {exc.__class__.__name__}: {exc}"
        logger.exception("Agent crashed")

    reply, handoff_ticket = _handoff(ctx, steps, len(steps) + 1, user_text, why)
    return _finish(reply, steps, provider, refund_id, handoff_ticket or ticket_id, approval_id, True)


def _finish(reply, steps, provider, refund_id, ticket_id, approval_id, fallback):
    return AgentResult(
        reply=reply,
        citations=_collect_citations(steps),
        steps=steps,
        provider=provider,
        refund_id=refund_id,
        ticket_id=ticket_id,
        approval_id=approval_id,
        fallback_used=fallback,
    )
