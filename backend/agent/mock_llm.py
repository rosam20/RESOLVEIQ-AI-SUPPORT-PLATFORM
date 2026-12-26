"""Offline, deterministic rule-based stand-in for a tool-calling LLM (demo mode).

Lets the entire platform (agent loop, 6 tools, hybrid RAG, refund rules, approvals,
UI traces, tests, and eval suite) run cleanly with zero API keys or internet access.
"""
import json
import re

from .embeddings import tokenize
from .llm import BaseLLM, LLMResponse, ToolCall

ORDER_RE = re.compile(r"(?:order\s*(?:no\.?|number|id)?\s*#?\s*|#)(\d{3,10})", re.I)
BARE_NUM_RE = re.compile(r"\b(\d{4,10})\b")

HUMAN_RE = re.compile(
    r"\b(human|representative|supervisor|manager|escalat\w+|complain\w*|real person|"
    r"(?:talk|speak) (?:to|with) (?:a |an |the )?(?:person|agent|someone|support))\b",
    re.I,
)
SUBSCRIPTION_ISSUE_RE = re.compile(
    r"\b(payment\s+(?:was\s+)?deducted|subscription\s+(?:is\s+)?(?:still\s+)?inactive|double\s+charg\w+)\b",
    re.I,
)
REFUND_RE = re.compile(
    r"\b(refund\w*|return\w*|money back|reimburs\w*|send (?:it )?back|replace\w*|damag\w*|broke\w*|broken|"
    r"crack\w*|defect\w*|faulty|not working|stopped working|wrong (?:item|product)|not as described)\b",
    re.I,
)
CANCEL_RE = re.compile(r"\bcancel\w*", re.I)
TRACK_RE = re.compile(r"\b(where|track\w*|status|arriv\w*|deliver\w*|shipped|shipping|when will|eta)\b", re.I)
WHERE_RE = re.compile(r"\b(where|track\w*|status)\b", re.I)
LIST_RE = re.compile(r"\b(my orders|all (?:my )?orders|order history|recent orders|list (?:my )?orders)\b", re.I)
POLICY_Q_RE = re.compile(
    r"\b(policy|policies|how (?:long|many|much|do|does|can)|what(?:'s| is| are)|do you|can i|am i|is there|"
    r"warranty|hours|when|benefits|subscription|login|password|locked|reset)\b",
    re.I,
)
GREETING_RE = re.compile(r"^\s*(hi|hello|hey|good (?:morning|afternoon|evening))\b", re.I)
THANKS_RE = re.compile(r"^\s*(thanks|thank you|thx|ok thanks|great thanks)\b", re.I)

REASON_PATTERNS = [
    ("damaged", re.compile(r"damag\w*|broke\w*|broken|crack\w*|shatter\w*|torn|dent\w*|scratch\w*|smash\w*", re.I)),
    ("defective", re.compile(r"defect\w*|faulty|not working|stopped working|doesn'?t work|does not work|won'?t (?:turn on|charge|work)|malfunction\w*", re.I)),
    ("wrong_item", re.compile(r"wrong (?:item|product)|different (?:item|product)|not what i ordered|incorrect item", re.I)),
    ("not_as_described", re.compile(r"not as described|not as advertised|looks different|fake|misleading", re.I)),
    ("change_of_mind", re.compile(
        r"chang\w+ (?:of )?(?:my )?mind|don'?t (?:like|want|need)|do not (?:like|want|need)|no longer (?:need|want)|"
        r"doesn'?t fit|does not fit|too (?:small|big|large|tight|loose)|wrong size|not needed|unwanted|by mistake", re.I)),
]
REASON_LABELS = {
    "damaged": "damaged item",
    "defective": "defective item",
    "wrong_item": "wrong item received",
    "not_as_described": "item not as described",
    "change_of_mind": "change of mind",
}


def extract_order(text):
    match = ORDER_RE.search(text) or BARE_NUM_RE.search(text)
    return match.group(1) if match else None


def detect_reason(text):
    for name, pattern in REASON_PATTERNS:
        if pattern.search(text):
            return name
    return None


def _intent(text):
    has_order = bool(extract_order(text))
    if THANKS_RE.search(text) and len(text.split()) <= 5:
        return "thanks"
    if GREETING_RE.search(text) and len(text.split()) <= 4:
        return "greeting"
    if SUBSCRIPTION_ISSUE_RE.search(text):
        return "billing_escalation"
    if HUMAN_RE.search(text):
        return "human"
    if CANCEL_RE.search(text):
        return "cancel" if has_order or not POLICY_Q_RE.search(text) else "policy"
    if REFUND_RE.search(text):
        if has_order:
            return "refund"
        return "policy" if POLICY_Q_RE.search(text) else "refund"
    if LIST_RE.search(text):
        return "list"
    if TRACK_RE.search(text):
        if has_order:
            return "track"
        if WHERE_RE.search(text) and not POLICY_Q_RE.search(text):
            return "track"
        return "policy"
    if POLICY_Q_RE.search(text):
        return "policy"
    return None


def _best_sentences(query, text, n=2):
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.replace("\n", " ")) if s.strip()]
    if len(sentences) <= n:
        return " ".join(sentences)
    q = set(tokenize(query))
    asks_duration = bool(re.search(r"\bhow (?:long|many|much|fast|soon)\b|\bwhen\b|\btimeline\b", query, re.I))

    def score(i):
        s = len(q & set(tokenize(sentences[i])))
        if asks_duration and re.search(r"\d", sentences[i]):
            s += 2
        return s

    scored = sorted(range(len(sentences)), key=lambda i: (-score(i), i))
    keep = sorted(scored[:n])
    return " ".join(sentences[i] for i in keep)


class MockLLM(BaseLLM):
    provider = "mock"

    def chat(self, *, system, messages, tools):
        last = max(i for i, m in enumerate(messages) if m["role"] == "user")
        self.text = messages[last]["content"].strip()
        self.history = [m["content"] for m in messages[:last] if m["role"] == "user"]
        self.results = {}
        self.calls_made = 0
        for m in messages[last + 1:]:
            if m["role"] == "tool":
                self.calls_made += 1
                try:
                    self.results[m["name"]] = json.loads(m["content"])
                except (ValueError, KeyError):
                    self.results[m.get("name", "?")] = {}
        match = re.search(r"customer you are talking to is ([^.\n]+)", system)
        self.customer = match.group(1).strip() if match else "there"
        return self._decide()

    def _call(self, name, args, thought=""):
        return LLMResponse(text=thought, tool_calls=[ToolCall(id=f"mock_{self.calls_made + 1}", name=name, args=args)])

    @staticmethod
    def _say(text):
        return LLMResponse(text=text)

    def _order_number(self):
        found = extract_order(self.text)
        if found:
            return found
        for previous in reversed(self.history[-4:]):
            found = extract_order(previous)
            if found:
                return found
        return None

    def _reason(self):
        found = detect_reason(self.text)
        if found:
            return found
        for previous in reversed(self.history[-4:]):
            found = detect_reason(previous)
            if found:
                return found
        return None

    def _conversation_summary(self):
        return " | ".join((self.history[-3:] + [self.text]))[:600]

    def _orders_listing(self):
        orders = self.results.get("list_my_orders", {}).get("orders", [])
        if not orders:
            return "I couldn't find any orders on your account."
        lines = [f"#{o['order_number']} ({o['status'].lower()}): {', '.join(o['items'])}" for o in orders[:6]]
        return "Here are your recent orders:\n" + "\n".join(lines)

    def _decide(self):
        intent = _intent(self.text)
        if intent is None:
            if extract_order(self.text) or detect_reason(self.text):
                for previous in reversed(self.history[-4:]):
                    prior = _intent(previous)
                    if prior in {"refund", "cancel", "track"}:
                        intent = prior
                        break
            intent = intent or "policy"
        handler = {
            "greeting": self._greeting,
            "thanks": lambda: self._say("You're welcome! Is there anything else I can help you with?"),
            "human": self._human,
            "billing_escalation": self._billing_escalation,
            "refund": self._refund,
            "cancel": self._cancel,
            "track": self._track,
            "list": self._list,
            "policy": self._policy,
        }[intent]
        return handler()

    def _greeting(self):
        return self._say(
            f"Hi {self.customer}! I'm Aria, ResolveIQ's AI support assistant. I can check your orders, "
            "search store and subscription policies, submit refund requests, triage billing issues, "
            "and escalate to a human agent. How can I help you today?"
        )

    def _billing_escalation(self):
        if "classify_issue" not in self.results:
            return self._call(
                "classify_issue", {"text": self.text}, thought="Classifying the billing issue first."
            )
        if "search_policy" not in self.results:
            return self._call(
                "search_policy",
                {"query": "payment deducted subscription inactive billing"},
                thought="Looking up the subscription activation policy.",
            )
        if "create_ticket" not in self.results:
            return self._call(
                "create_ticket",
                {
                    "subject": "Urgent billing check: payment deducted / subscription inactive",
                    "summary": self._conversation_summary(),
                    "priority": "high",
                },
                thought="Unmatched payment requires human billing verification and approval.",
            )
        ticket = self.results["create_ticket"]
        approval_id = ticket.get("approval_id")
        return self._say(
            "Based on our Subscription Policy (Payment deducted but subscription inactive), billing support "
            "must verify your transaction reference before confirming activation. I've created high-priority "
            f"support ticket #{ticket.get('ticket_id')}"
            + (f" and queued human approval #{approval_id}." if approval_id else ".")
            + " Please do not worry — no refund or charge change has been claimed automatically."
        )

    def _ask_which_order(self, what):
        if "list_my_orders" not in self.results:
            return self._call("list_my_orders", {}, thought="I need to know which order this is about.")
        return self._say(f"Happy to help {what}. Which order is it about?\n{self._orders_listing()}")

    def _human(self):
        order_no = extract_order(self.text) or self._order_number()
        if "create_ticket" not in self.results:
            subject = "Customer asked for a human agent" + (f" (order {order_no})" if order_no else "")
            return self._call(
                "create_ticket",
                {"subject": subject, "summary": self._conversation_summary(), "priority": "normal"},
                thought="The customer requested a human agent, creating a support ticket.",
            )
        ticket = self.results["create_ticket"]
        return self._say(
            f"Done. I've created support ticket #{ticket.get('ticket_id')} with a summary of our chat. "
            "A human agent will reply within one business day (support hours: Mon-Sat, 9 AM-7 PM IST)."
        )

    def _list(self):
        if "list_my_orders" not in self.results:
            return self._call("list_my_orders", {}, thought="Fetching your recent orders.")
        return self._say(self._orders_listing())

    def _track(self):
        order_no = self._order_number()
        if not order_no:
            return self._ask_which_order("track an order")
        if "get_order" not in self.results:
            return self._call("get_order", {"order_number": order_no}, thought=f"Looking up order {order_no}.")
        order = self.results["get_order"]
        if not order.get("found"):
            return self._say(f"I couldn't find order {order_no} on your account. Could you double-check the number?")
        status = order["status"]
        number = order["order_number"]
        if status == "SHIPPED":
            return self._say(
                f"Order {number} is on its way with {order.get('carrier') or 'the carrier'} "
                f"(tracking number {order.get('tracking_number')}). Estimated delivery: {order.get('estimated_delivery')}."
            )
        if status == "DELIVERED":
            return self._say(
                f"Order {number} was delivered on {order.get('delivered_on')} ({order.get('days_since_delivery')} days ago). "
                "If something is wrong with it, tell me and I can start a refund request."
            )
        if status == "CANCELLED":
            return self._say(f"Order {number} was cancelled.")
        return self._say(
            f"Order {number} is {status.lower()} and hasn't shipped yet. Orders usually ship within 24 hours of payment."
        )

    def _cancel(self):
        order_no = self._order_number()
        if not order_no:
            return self._ask_which_order("with a cancellation")
        if "get_order" not in self.results:
            return self._call("get_order", {"order_number": order_no}, thought=f"Checking status of order {order_no}.")
        order = self.results["get_order"]
        if not order.get("found"):
            return self._say(f"I couldn't find order {order_no} on your account. Could you double-check the number?")
        status = order["status"]
        if status in {"PLACED", "PROCESSING"}:
            if "create_ticket" not in self.results:
                return self._call(
                    "create_ticket",
                    {
                        "subject": f"Cancellation request: order {order['order_number']}",
                        "summary": self._conversation_summary(),
                        "priority": "high",
                    },
                    thought="Order has not shipped yet; raising a high-priority cancellation ticket.",
                )
            ticket = self.results["create_ticket"]
            return self._say(
                f"Order {order['order_number']} hasn't shipped yet, so it can be cancelled. I've raised high-priority ticket "
                f"#{ticket.get('ticket_id')} for our team to stop it. Full refunds return to your original payment "
                "method within 5-7 business days (cancellation policy)."
            )
        if "search_policy" not in self.results:
            return self._call("search_policy", {"query": "cancel order after shipment"}, thought="Checking cancellation policy.")
        if status == "SHIPPED":
            return self._say(
                f"Order {order['order_number']} has already shipped, so it can't be cancelled now. Once delivered you can "
                "return it within 14 days for change of mind, or 30 days if damaged or defective."
            )
        if status == "CANCELLED":
            return self._say(f"Order {order['order_number']} is already cancelled.")
        return self._say(
            f"Order {order['order_number']} has already been delivered, so it can't be cancelled. You can still return it "
            "under our refund policy. Tell me what went wrong."
        )

    def _policy(self):
        if "search_policy" not in self.results:
            return self._call("search_policy", {"query": self.text}, thought="Searching the knowledge base.")
        hits = self.results["search_policy"].get("results", [])
        if not hits:
            return self._say(
                "I'm not sure about that, and I don't want to guess. Say 'talk to a human' and I'll create "
                "a support ticket so a team member can help."
            )
        best = hits[0]
        answer = _best_sentences(self.text, best["text"])
        return self._say(f"Based on our {best['source']} ({best['heading']}): {answer}")

    def _refund(self):
        order_no = self._order_number()
        if not order_no:
            return self._ask_which_order("with a refund")
        if "get_order" not in self.results:
            return self._call("get_order", {"order_number": order_no}, thought=f"Looking up order {order_no}.")
        order = self.results["get_order"]
        if not order.get("found"):
            return self._say(f"I couldn't find order {order_no} on your account. Could you double-check the order number?")
        reason = self._reason()
        if not reason:
            return self._say(
                f"I found order {order['order_number']}. What's the reason for the refund: damaged, defective, "
                "wrong item, not as described, or changed your mind?"
            )
        if "search_policy" not in self.results:
            return self._call(
                "search_policy",
                {"query": f"{REASON_LABELS[reason]} refund return policy window"},
                thought="Verifying the refund policy window.",
            )
        if "request_refund" not in self.results:
            return self._call(
                "request_refund",
                {"order_number": order["order_number"], "reason_category": reason, "reason_details": self.text[:500]},
                thought="Submitting the refund request for deterministic validation.",
            )
        return self._finish_refund(order, self.results["request_refund"])

    def _finish_refund(self, order, result):
        status = result.get("status")
        if status == "submitted":
            basis = result.get("policy_basis") or [{"source": "Refund Policy", "heading": "How refunds are approved and paid"}]
            label = f"{basis[0]['source']} - {basis[0]['heading']}"
            extra = (" " + " ".join(result.get("notes", []))) if result.get("notes") else ""
            return self._say(
                f"I've submitted refund request #{result['refund_id']} for ₹{result['amount']} "
                f"({', '.join(result.get('items', []))}). It's now pending approval by our support team, usually within one "
                f"business day, and goes back to your original payment method 5-7 business days after approval. "
                f"Policy basis: {label}.{extra}"
            )
        if status == "ineligible":
            reasons = " ".join(result.get("reasons", []))
            if result.get("needs_human_review"):
                if "create_ticket" not in self.results:
                    return self._call(
                        "create_ticket",
                        {
                            "subject": f"Refund review needed: order {order['order_number']}",
                            "summary": self._conversation_summary(),
                            "priority": "normal",
                        },
                        thought="This refund reason requires manual review.",
                    )
                ticket = self.results["create_ticket"]
                return self._say(
                    f"{reasons} I've created ticket #{ticket.get('ticket_id')} so a team member can review it."
                )
            return self._say(
                f"I'm sorry, I can't submit a refund request for order {order['order_number']}. {reasons} "
                "Say 'talk to a human' if you'd like a team member to review it."
            )
        return self._say(
            "Sorry, something went wrong while submitting that request. Say 'talk to a human' and I'll open a ticket."
        )
