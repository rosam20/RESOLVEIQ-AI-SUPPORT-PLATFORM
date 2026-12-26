from decimal import Decimal

from django.test import TestCase

from store.models import Order
from support.models import RefundRequest
from support.refund_rules import ALL_POLICY_REFERENCES, Reason, evaluate_refund

from .helpers import load_demo


class RefundRulesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.asha, cls.ravi, _, _ = load_demo()

    def _order(self, num):
        return Order.objects.prefetch_related("items__product").get(order_number=num)

    def test_damaged_fresh_order_includes_shipping(self):
        d = evaluate_refund(self._order("1023"), Reason.DAMAGED)
        self.assertTrue(d.eligible)
        self.assertTrue(d.include_shipping)
        self.assertEqual(d.amount, Decimal("2548.00"))

    def test_change_of_mind_fresh_order_excludes_shipping(self):
        d = evaluate_refund(self._order("1023"), Reason.CHANGE_OF_MIND)
        self.assertTrue(d.eligible)
        self.assertFalse(d.include_shipping)
        self.assertEqual(d.amount, Decimal("2499.00"))

    def test_change_of_mind_after_14_days_refused(self):
        d = evaluate_refund(self._order("1024"), Reason.CHANGE_OF_MIND)
        self.assertFalse(d.eligible)
        self.assertIn("14 days", d.reasons[0])

    def test_damaged_after_20_days_allowed_within_30(self):
        d = evaluate_refund(self._order("1024"), Reason.DAMAGED)
        self.assertTrue(d.eligible)
        self.assertEqual(d.amount, Decimal("3999.00"))

    def test_outside_every_window_refused(self):
        d = evaluate_refund(self._order("1027"), Reason.DEFECTIVE)
        self.assertFalse(d.eligible)
        self.assertIn("45 days", d.reasons[0])

    def test_mixed_order_change_of_mind_excludes_final_sale(self):
        d = evaluate_refund(self._order("1026"), Reason.CHANGE_OF_MIND)
        self.assertTrue(d.eligible)
        self.assertEqual(d.amount, Decimal("1598.00"))
        self.assertTrue(any("Innerwear" in n for n in d.notes))

    def test_mixed_order_damaged_includes_all_and_shipping(self):
        d = evaluate_refund(self._order("1026"), Reason.DAMAGED)
        self.assertTrue(d.eligible)
        self.assertEqual(d.amount, Decimal("2246.00"))

    def test_undelivered_order_refused(self):
        d = evaluate_refund(self._order("1025"), Reason.DAMAGED)
        self.assertFalse(d.eligible)
        self.assertIn("not delivered", d.reasons[0].lower())

    def test_other_reason_requests_human_review(self):
        d = evaluate_refund(self._order("1023"), Reason.OTHER)
        self.assertFalse(d.eligible)
        self.assertTrue(d.needs_human_review)

    def test_duplicate_refund_blocked(self):
        order = self._order("1023")
        r = RefundRequest.objects.create(
            order=order,
            user=self.asha,
            reason_category=Reason.DAMAGED,
            amount=Decimal("2548.00"),
            status=RefundRequest.Status.PENDING,
        )
        r.items.set(order.items.all())
        d = evaluate_refund(order, Reason.DAMAGED)
        self.assertFalse(d.eligible)
        self.assertIn("already exists", d.reasons[0].lower())

    def test_all_policy_references_exist_in_markdown(self):
        from agent.rag import load_policy_chunks

        chunks = load_policy_chunks(include_db_docs=False)
        pairs = {(c["title"], c["heading"]) for c in chunks}
        for ref in ALL_POLICY_REFERENCES:
            self.assertIn(ref, pairs, f"Missing policy heading: {ref}")
