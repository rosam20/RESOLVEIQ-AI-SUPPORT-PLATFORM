"""Write-side business operations shared by the REST API and the AI agent tools."""
from django.db import transaction
from django.utils import timezone

from store.models import Order

from .classifier import classify_ticket
from .models import AgentLog, Approval, RefundRequest, Ticket
from .refund_rules import evaluate_refund


class DecisionError(Exception):
    pass


def normalize_priority(value: str) -> str:
    val = str(value or "").strip().lower()
    if val == "medium":
        return Ticket.Priority.NORMAL
    if val in Ticket.Priority.values:
        return val
    return Ticket.Priority.NORMAL


def get_user_order(user, order_number):
    """Single access-control gate: return the order only if it belongs to `user`."""
    number = str(order_number).strip().lstrip("#")
    return (
        Order.objects.filter(customer=user, order_number=number)
        .prefetch_related("items__product", "refund_requests")
        .first()
    )


def create_refund_request(user, order, reason, details="", skus=None, conversation=None):
    """Evaluate policy and, if eligible, create a PENDING_APPROVAL refund request atomically."""
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        fresh = Order.objects.prefetch_related("items__product").get(pk=locked.pk)
        decision = evaluate_refund(fresh, reason, skus)
        if not decision.eligible:
            return None, decision
        refund = RefundRequest.objects.create(
            order=fresh,
            user=user,
            conversation=conversation,
            reason_category=reason,
            reason_details=(details or "")[:1000],
            amount=decision.amount,
            citations=[{"source": s, "heading": h} for s, h in decision.policy_basis],
        )
        refund.items.set(decision.items)
        return refund, decision


def create_ticket(user, subject, description="", priority=None, conversation=None, order=None, auto_classify=True):
    """Create a support ticket. Re-uses an open ticket with the same subject in the same conversation."""
    subject = (subject or "Customer needs help").strip()[:200]
    description = (description or "").strip()[:4000]
    if conversation is not None:
        existing = Ticket.objects.filter(
            user=user,
            conversation=conversation,
            subject=subject,
            status__in=[Ticket.Status.OPEN, Ticket.Status.IN_PROGRESS, Ticket.Status.WAITING_APPROVAL],
        ).first()
        if existing:
            return existing

    category = Ticket.Category.OTHER
    sentiment = "neutral"
    derived_priority = Ticket.Priority.NORMAL
    if auto_classify:
        info = classify_ticket(f"{subject} {description}")
        category = info["category"]
        sentiment = info["sentiment"]
        derived_priority = info["priority"]

    final_priority = normalize_priority(priority) if priority else derived_priority
    return Ticket.objects.create(
        user=user,
        conversation=conversation,
        order=order,
        subject=subject,
        description=description,
        category=category,
        sentiment=sentiment,
        priority=final_priority,
    )


def request_escalation_approval(user, ticket, action="escalate_ticket", reason="", conversation=None):
    """Create (or reuse) a pending Approval record for a ticket and mark it waiting_approval."""
    with transaction.atomic():
        approval, created = Approval.objects.get_or_create(
            ticket=ticket,
            action=action[:40],
            status=Approval.Status.PENDING,
            defaults={
                "requested_by": user,
                "reason": (reason or "High priority or insufficient policy evidence.")[:1000],
            },
        )
        if ticket.status != Ticket.Status.RESOLVED:
            ticket.status = Ticket.Status.WAITING_APPROVAL
            ticket.save(update_fields=["status", "updated_at"])
        return approval, created


def decide_refund(refund_id, admin_user, decision, note=""):
    """Approve or reject a pending refund request."""
    decision = str(decision or "").strip().lower()
    if decision not in {"approve", "reject"}:
        raise DecisionError("decision must be 'approve' or 'reject'.")
    note = (note or "").strip()
    if decision == "reject" and not note:
        raise DecisionError("Please add a note explaining the rejection.")
    with transaction.atomic():
        try:
            refund = RefundRequest.objects.select_for_update().select_related("order", "user").get(pk=refund_id)
        except RefundRequest.DoesNotExist as exc:
            raise DecisionError("Refund request not found.") from exc
        if refund.status != RefundRequest.Status.PENDING:
            raise DecisionError(f"Refund #{refund.pk} was already {refund.get_status_display().lower()}.")
        refund.status = RefundRequest.Status.APPROVED if decision == "approve" else RefundRequest.Status.REJECTED
        refund.admin_note = note[:1000]
        refund.decided_by = admin_user
        refund.decided_at = timezone.now()
        refund.save(update_fields=["status", "admin_note", "decided_by", "decided_at"])
        AgentLog.objects.create(
            conversation=refund.conversation,
            actor=admin_user,
            kind=AgentLog.Kind.APPROVAL,
            tool_name="refund_decision",
            arguments={"refund_id": refund.id, "decision": decision, "note": note[:200]},
            result={"status": refund.status, "amount": str(refund.amount)},
            summary=f"Staff {decision}d refund #{refund.id} for order {refund.order.order_number}",
            success=True,
        )
    return refund


def decide_approval(approval_id, admin_user, decision, note=""):
    """Approve or reject a pending escalation approval request."""
    decision = str(decision or "").strip().lower()
    if decision not in {"approve", "reject"}:
        raise DecisionError("decision must be 'approve' or 'reject'.")
    note = (note or "").strip()
    with transaction.atomic():
        try:
            approval = Approval.objects.select_for_update().select_related("ticket").get(pk=approval_id)
        except Approval.DoesNotExist as exc:
            raise DecisionError("Approval request not found.") from exc
        if approval.status != Approval.Status.PENDING:
            raise DecisionError("This approval request has already been reviewed.")
        approval.status = Approval.Status.APPROVED if decision == "approve" else Approval.Status.REJECTED
        approval.decision_note = note[:1000]
        approval.reviewed_by = admin_user
        approval.reviewed_at = timezone.now()
        approval.save(update_fields=["status", "decision_note", "reviewed_by", "reviewed_at"])
        ticket = approval.ticket
        ticket.status = Ticket.Status.ESCALATED if decision == "approve" else Ticket.Status.IN_PROGRESS
        ticket.save(update_fields=["status", "updated_at"])
        AgentLog.objects.create(
            ticket=ticket,
            actor=admin_user,
            kind=AgentLog.Kind.APPROVAL,
            tool_name="human_approval",
            arguments={"approval_id": approval.id, "decision": decision, "note": note[:200]},
            result={"status": approval.status, "ticket_status": ticket.status},
            summary=f"Staff {decision}d approval #{approval.id} ({approval.action})",
            success=True,
        )
    return approval
