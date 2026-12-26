"""Safe, customer-isolated tools the ResolveIQ AI agent can invoke.

Security guarantees:
  * User identity comes strictly from server-side ToolContext (never from LLM arguments).
  * Every order query filters by `customer=ctx.user`.
  * Refund eligibility and amounts are computed by deterministic Python (`support/refund_rules.py`).
  * High-priority escalations & refunds ALWAYS require human approval before taking effect.
  * Every tool returns structured data; errors never crash the agent loop.
"""
import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from django.utils import timezone

from store.models import Order
from support import services
from support.classifier import classify_ticket
from support.models import Ticket
from support.refund_rules import REASONS

from . import rag

logger = logging.getLogger(__name__)

NOT_FOUND = "No order with that number was found on your account."


@dataclass(frozen=True)
class ToolContext:
    user: Any
    conversation: Any = None
    ticket: Any = None


class ToolError(Exception):
    """Raised when the model passes invalid tool arguments."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable


def _money(value):
    return f"{Decimal(value):.2f}"


def _item_payload(item):
    return {
        "sku": item.product.sku,
        "name": item.product.name,
        "quantity": item.quantity,
        "unit_price": _money(item.unit_price),
        "returnable_for_change_of_mind": item.product.is_returnable,
    }


# ---------------------------------------------------------------------- Handlers
def list_my_orders(ctx):
    orders = (
        Order.objects.filter(customer=ctx.user)
        .prefetch_related("items__product")
        .order_by("-placed_at")[:10]
    )
    return {
        "orders": [
            {
                "order_number": o.order_number,
                "status": o.status,
                "placed_on": o.placed_at.date().isoformat(),
                "items": [i.product.name for i in o.items.all()],
                "total": _money(o.total),
            }
            for o in orders
        ]
    }


def get_order(ctx, order_number):
    order = services.get_user_order(ctx.user, order_number)
    if order is None:
        return {"found": False, "message": NOT_FOUND}
    now = timezone.now()
    days = max((now - order.delivered_at).days, 0) if order.delivered_at else None
    return {
        "found": True,
        "order_number": order.order_number,
        "status": order.status,
        "placed_on": order.placed_at.date().isoformat(),
        "delivered_on": order.delivered_at.date().isoformat() if order.delivered_at else None,
        "days_since_delivery": days,
        "estimated_delivery": order.estimated_delivery.isoformat() if order.estimated_delivery else None,
        "carrier": order.carrier or None,
        "tracking_number": order.tracking_number or None,
        "items": [_item_payload(i) for i in order.items.all()],
        "subtotal": _money(order.subtotal),
        "shipping_fee": _money(order.shipping_fee),
        "total": _money(order.total),
        "refund_requests": [
            {"id": r.id, "status": r.status, "amount": _money(r.amount)}
            for r in order.refund_requests.all()
        ],
    }


def search_policy(ctx, query):
    results = rag.search(query)
    if not results:
        return {
            "results": [],
            "note": "No relevant knowledge-base section found. Do not guess; offer to create a support ticket.",
        }
    return {
        "results": [
            {
                "source": r["source"],
                "heading": r["heading"],
                "text": r["text"],
                "origin": r.get("origin", "file"),
                "relevance": r["score"],
            }
            for r in results
        ]
    }


def classify_issue(ctx, text):
    return classify_ticket(text)


def request_refund(ctx, order_number, reason_category, reason_details="", skus=None):
    order = services.get_user_order(ctx.user, order_number)
    if order is None:
        return {"status": "error", "message": NOT_FOUND}
    refund, decision = services.create_refund_request(
        ctx.user, order, reason_category, reason_details, skus, conversation=ctx.conversation
    )
    basis = [{"source": s, "heading": h} for s, h in decision.policy_basis]
    if refund is None:
        return {
            "status": "ineligible",
            "reasons": decision.reasons,
            "needs_human_review": decision.needs_human_review,
            "policy_basis": basis,
            "next_step": "Explain clearly and offer to escalate to a human with create_ticket if needed.",
        }
    return {
        "status": "submitted",
        "refund_id": refund.id,
        "amount": _money(refund.amount),
        "currency": "INR",
        "items": [i.product.name for i in decision.items],
        "notes": decision.notes,
        "policy_basis": basis,
        "message": (
            f"Refund request #{refund.id} was submitted and is PENDING APPROVAL by a support staff member. "
            "It is not approved yet; approval usually takes one business day."
        ),
    }


def create_ticket(ctx, subject, summary="", priority="normal"):
    ticket = services.create_ticket(
        ctx.user,
        subject,
        description=summary,
        priority=priority,
        conversation=ctx.conversation,
    )
    approval_id = None
    if priority == Ticket.Priority.HIGH:
        approval, _ = services.request_escalation_approval(
            ctx.user,
            ticket,
            action="escalate_ticket",
            reason=f"High-priority escalation created by AI agent: {subject}",
            conversation=ctx.conversation,
        )
        approval_id = approval.id
    return {
        "status": "created",
        "ticket_id": ticket.id,
        "priority": ticket.priority,
        "category": ticket.category,
        "approval_id": approval_id,
        "message": (
            f"Support ticket #{ticket.id} was created"
            + (f" and queued for human approval (#{approval_id})" if approval_id else "")
            + ". A human agent will reply within one business day."
        ),
    }


# ---------------------------------------------------------------------- Registry
TOOLS = {
    t.name: t
    for t in [
        Tool(
            "list_my_orders",
            "List the signed-in customer's recent orders (up to 10).",
            {"type": "object", "properties": {}, "required": []},
            list_my_orders,
        ),
        Tool(
            "get_order",
            "Get full details of ONE order belonging to the signed-in customer.",
            {
                "type": "object",
                "properties": {"order_number": {"type": "string", "description": "e.g. '1023'"}},
                "required": ["order_number"],
            },
            get_order,
        ),
        Tool(
            "search_policy",
            "Search store policies and ResolveIQ knowledge-base documents (refunds, shipping, "
            "cancellations, warranty, subscriptions, account access, support contact).",
            {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Natural-language search query."}},
                "required": ["query"],
            },
            search_policy,
        ),
        Tool(
            "classify_issue",
            "Classify a customer message into category (billing, refund, shipping, account, technical, other), "
            "sentiment, and priority (low, normal, high).",
            {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "Issue text to classify."}},
                "required": ["text"],
            },
            classify_issue,
        ),
        Tool(
            "request_refund",
            "Submit a refund REQUEST for an order. Server policy rules calculate eligibility and amount; "
            "every eligible request starts as PENDING_APPROVAL for human staff review.",
            {
                "type": "object",
                "properties": {
                    "order_number": {"type": "string"},
                    "reason_category": {"type": "string", "enum": REASONS},
                    "reason_details": {"type": "string"},
                    "skus": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["order_number", "reason_category"],
            },
            request_refund,
        ),
        Tool(
            "create_ticket",
            "Escalate an issue to human support by creating a ticket. High-priority tickets also "
            "enter the human-in-the-loop approval queue.",
            {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "summary": {"type": "string"},
                    "priority": {"type": "string", "enum": [p.value for p in Ticket.Priority]},
                },
                "required": ["subject"],
            },
            create_ticket,
        ),
    ]
}


def tool_specs():
    return [{"name": t.name, "description": t.description, "parameters": t.parameters} for t in TOOLS.values()]


# -------------------------------------------------------------------- Validation
def _clean_args(schema, args):
    if not isinstance(args, dict):
        raise ToolError("Tool arguments must be a JSON object.")
    props = schema.get("properties", {})
    cleaned = {}
    for key, value in args.items():
        if key not in props:
            logger.warning("Ignoring unexpected tool argument %r", key)
            continue
        spec = props[key]
        if spec.get("type") == "string":
            if value is None:
                continue
            if not isinstance(value, (str, int)):
                raise ToolError(f"'{key}' must be text.")
            value = str(value).strip()
            if "enum" in spec and value not in spec["enum"]:
                raise ToolError(f"'{key}' must be one of: {', '.join(spec['enum'])}.")
        elif spec.get("type") == "array":
            if value is None:
                continue
            if not isinstance(value, list) or not all(isinstance(v, (str, int)) for v in value):
                raise ToolError(f"'{key}' must be a list of text values.")
            value = [str(v).strip() for v in value][:20]
        cleaned[key] = value
    for key in schema.get("required", []):
        if cleaned.get(key) in (None, "", []):
            raise ToolError(f"Missing required argument: {key}.")
    return cleaned


def summarize(name, args, result):
    if "error" in result:
        return f"{name} failed: {result['error']}"[:300]
    if name == "list_my_orders":
        return f"Listed your recent orders ({len(result.get('orders', []))})"
    if name == "get_order":
        if not result.get("found"):
            return f"Order {args.get('order_number')} was not found on your account"
        text = f"Looked up order {result['order_number']} (status: {result['status'].lower()}"
        if result.get("days_since_delivery") is not None:
            text += f", delivered {result['days_since_delivery']} days ago"
        return text + ")"
    if name == "search_policy":
        hits = result.get("results", [])
        if not hits:
            return "Searched knowledge base: no relevant section found"
        return f"Searched knowledge base: {len(hits)} section(s), top '{hits[0]['source']} > {hits[0]['heading']}'"
    if name == "classify_issue":
        return (
            f"Classified issue as {result.get('category', 'other')} "
            f"({result.get('priority', 'normal')} priority, {result.get('sentiment', 'neutral')})"
        )
    if name == "request_refund":
        if result.get("status") == "submitted":
            return f"Submitted refund request #{result['refund_id']} for ₹{result['amount']} (pending approval)"
        if result.get("status") == "ineligible":
            return ("Refund not eligible: " + (result["reasons"][0] if result.get("reasons") else "policy"))[:300]
        return "Refund request failed: " + result.get("message", "unknown error")
    if name == "create_ticket":
        base = f"Created support ticket #{result.get('ticket_id')} ({result.get('priority', 'normal')} priority)"
        if result.get("approval_id"):
            base += f" + approval #{result['approval_id']}"
        return base
    return name


def run_tool(name, args, ctx):
    tool = TOOLS.get(name)
    if tool is None:
        result = {"error": f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}."}
        return result, summarize(name, args or {}, result)
    try:
        cleaned = _clean_args(tool.parameters, args or {})
        result = tool.handler(ctx, **cleaned)
    except ToolError as exc:
        result = {"error": str(exc)}
        cleaned = args if isinstance(args, dict) else {}
    except Exception:  # noqa: BLE001
        logger.exception("Tool %s crashed", name)
        result = {"error": "The tool failed unexpectedly. Try again or hand the case to a human."}
        cleaned = args if isinstance(args, dict) else {}
    return result, summarize(name, cleaned, result)
