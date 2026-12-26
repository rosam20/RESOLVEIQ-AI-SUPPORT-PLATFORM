"""Deterministic refund business rules.

The LLM never decides whether a refund is allowed and never chooses the amount.
It only *proposes* a request (order, reason, optional SKUs); this module applies the
store policy in plain Python, so the outcome is predictable, testable, and cannot be
manipulated by prompt injection.
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

CHANGE_OF_MIND_DAYS = 14
FAULT_DAYS = 30


class Reason:
    DAMAGED = "damaged"
    DEFECTIVE = "defective"
    WRONG_ITEM = "wrong_item"
    NOT_AS_DESCRIBED = "not_as_described"
    CHANGE_OF_MIND = "change_of_mind"
    OTHER = "other"


REASONS = [
    Reason.DAMAGED,
    Reason.DEFECTIVE,
    Reason.WRONG_ITEM,
    Reason.NOT_AS_DESCRIBED,
    Reason.CHANGE_OF_MIND,
    Reason.OTHER,
]
SELLER_FAULT = {Reason.DAMAGED, Reason.DEFECTIVE, Reason.WRONG_ITEM, Reason.NOT_AS_DESCRIBED}

REASON_LABELS = {
    Reason.DAMAGED: "damaged item",
    Reason.DEFECTIVE: "defective item",
    Reason.WRONG_ITEM: "wrong item received",
    Reason.NOT_AS_DESCRIBED: "item not as described",
    Reason.CHANGE_OF_MIND: "change of mind",
    Reason.OTHER: "other reason",
}

POLICY_WINDOWS = ("Refund Policy", "Return windows")
POLICY_FAULT = ("Refund Policy", "Damaged, defective or wrong items")
POLICY_FINAL_SALE = ("Refund Policy", "Non-returnable items")
POLICY_PROCESS = ("Refund Policy", "How refunds are approved and paid")
POLICY_HUMAN = ("Refund Policy", "When a human reviews your case")
ALL_POLICY_REFERENCES = [POLICY_WINDOWS, POLICY_FAULT, POLICY_FINAL_SALE, POLICY_PROCESS, POLICY_HUMAN]


@dataclass
class RefundDecision:
    eligible: bool
    amount: Decimal = Decimal("0.00")
    items: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    policy_basis: list = field(default_factory=list)
    needs_human_review: bool = False
    include_shipping: bool = False


def _money(value):
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def evaluate_refund(order, reason, skus=None, now=None):
    """Apply the refund policy to `order`. `order.items` should be prefetched with products."""
    from .models import RefundRequest

    now = now or timezone.now()
    if reason not in REASONS:
        reason = Reason.OTHER

    def no(*reasons, basis=(), human=False):
        return RefundDecision(False, reasons=list(reasons), policy_basis=list(basis), needs_human_review=human)

    if order.status != order.Status.DELIVERED or not order.delivered_at:
        return no(
            f"This order is not delivered yet (status: {order.get_status_display().lower()}). "
            "Refunds can only be requested after delivery.",
            basis=[POLICY_WINDOWS],
        )

    all_items = list(order.items.all())
    items = all_items

    if skus:
        wanted = {str(s).strip().upper() for s in skus}
        items = [i for i in all_items if i.product.sku.upper() in wanted]
        if not items:
            return no("None of the requested items are part of this order.", basis=[POLICY_WINDOWS])

    if reason == Reason.OTHER:
        return no(
            "This kind of request needs a manual review by our support team.",
            basis=[POLICY_HUMAN],
            human=True,
        )

    fault = reason in SELLER_FAULT
    window = FAULT_DAYS if fault else CHANGE_OF_MIND_DAYS
    basis = [POLICY_FAULT] if fault else [POLICY_WINDOWS]
    days = max((now - order.delivered_at).days, 0)
    if days > window:
        return no(
            f"The order was delivered {days} days ago, and the return window for "
            f"{REASON_LABELS[reason]} is {window} days.",
            basis=basis,
        )

    notes = []

    active = RefundRequest.objects.filter(order=order, status__in=RefundRequest.ACTIVE_STATUSES)
    blocked_ids = set(active.values_list("items__id", flat=True))
    blocking = [i for i in items if i.id in blocked_ids]
    if blocking:
        first = active.first()
        items = [i for i in items if i.id not in blocked_ids]
        if not items:
            return no(
                f"A refund request (#{first.id}, {first.get_status_display().lower()}) already exists for this order.",
                basis=[POLICY_PROCESS],
            )
        notes.append("Items already covered by an earlier refund request were left out.")

    if reason == Reason.CHANGE_OF_MIND:
        final_sale = [i for i in items if not i.product.is_returnable]
        if final_sale:
            names = ", ".join(i.product.name for i in final_sale)
            items = [i for i in items if i.product.is_returnable]
            basis.append(POLICY_FINAL_SALE)
            if not items:
                return no(
                    f"{names} cannot be returned for change of mind because it is a non-returnable item.",
                    basis=basis,
                )
            notes.append(f"Not included (non-returnable for change of mind): {names}.")

    amount = sum((i.line_total for i in items), Decimal("0.00"))
    include_shipping = fault and len(items) == len(all_items) and order.shipping_fee > 0
    if include_shipping:
        amount += order.shipping_fee
        notes.append("Shipping fee included because the problem was on our side.")

    basis.append(POLICY_PROCESS)
    return RefundDecision(
        True,
        amount=_money(amount),
        items=items,
        notes=notes,
        policy_basis=basis,
        include_shipping=include_shipping,
    )
