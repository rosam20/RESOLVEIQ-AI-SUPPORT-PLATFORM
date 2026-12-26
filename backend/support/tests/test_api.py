from django.test import TestCase
from rest_framework.test import APIClient

from support.models import Approval, KnowledgeDocument, RefundRequest, Ticket

from .helpers import auth_client, load_demo


class UnifiedAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.asha, cls.ravi, cls.admin, cls.staff = load_demo()

    def test_jwt_login_and_me(self):
        client = APIClient()
        res = client.post("/api/auth/login/", {"username": "asha", "password": "demo1234"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        me = client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["username"], "asha")

    def test_register_new_customer(self):
        client = APIClient()
        res = client.post(
            "/api/auth/register/",
            {"username": "newbuyer", "email": "buyer@test.com", "first_name": "Neha", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertIn("access", res.data)

    def test_orders_customer_isolation(self):
        c = auth_client(self.asha)
        res = c.get("/api/orders/")
        nums = {o["order_number"] for o in res.data}
        self.assertIn("1023", nums)
        self.assertNotIn("2001", nums)

    def test_chat_end_to_end_and_admin_approval(self):
        cust = auth_client(self.asha)
        conv = cust.post("/api/conversations/", {}, format="json").data
        reply = cust.post(
            f"/api/conversations/{conv['id']}/messages/",
            {"content": "My order 1023 arrived damaged, I want a refund"},
            format="json",
        )
        self.assertEqual(reply.status_code, 201)
        refund_id = reply.data["refund"]["id"]
        self.assertEqual(reply.data["refund"]["status"], RefundRequest.Status.PENDING)

        # Customer cannot hit admin endpoint
        forbidden = cust.post(f"/api/admin/refunds/{refund_id}/decision/", {"decision": "approve"}, format="json")
        self.assertEqual(forbidden.status_code, 403)

        # Admin approves refund
        adm = auth_client(self.admin)
        ok = adm.post(
            f"/api/admin/refunds/{refund_id}/decision/",
            {"decision": "approve", "note": "Verified damage photo."},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["status"], RefundRequest.Status.APPROVED)

        # Admin can inspect full transcript
        tr = adm.get(f"/api/admin/conversations/{conv['id']}/")
        self.assertEqual(tr.status_code, 200)
        assistant_msg = [m for m in tr.data["messages"] if m["role"] == "assistant"][0]
        self.assertIn("arguments", assistant_msg["trace"][0])

    def test_ticket_crud_isolation_and_ask_ai(self):
        c_asha = auth_client(self.asha)
        created = c_asha.post(
            "/api/tickets/",
            {"subject": "Payment deducted issue", "description": "Payment deducted but subscription inactive"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        tid = created.data["id"]
        self.assertEqual(created.data["category"], "billing")
        self.assertEqual(created.data["priority"], "high")

        # Ravi cannot see Asha's ticket
        c_ravi = auth_client(self.ravi)
        self.assertEqual(c_ravi.get(f"/api/tickets/{tid}/").status_code, 404)

        # Ask AI on ticket triggers escalation approval
        ai = c_asha.post(f"/api/tickets/{tid}/ask-ai/", {"question": "Please check my payment"}, format="json")
        self.assertEqual(ai.status_code, 200)
        self.assertIsNotNone(ai.data["approval_id"])

        # Staff approves escalation
        c_staff = auth_client(self.staff)
        dec = c_staff.post(
            f"/api/approvals/{ai.data['approval_id']}/decision/",
            {"decision": "approve", "note": "Escalating to billing team."},
            format="json",
        )
        self.assertEqual(dec.status_code, 200)
        self.assertEqual(dec.data["status"], Approval.Status.APPROVED)
        self.assertEqual(Ticket.objects.get(pk=tid).status, Ticket.Status.ESCALATED)

    def test_knowledge_document_staff_only_and_searchable(self):
        cust = auth_client(self.asha)
        self.assertEqual(cust.post("/api/documents/", {"title": "X", "content": "Y"}, format="json").status_code, 403)

        staff = auth_client(self.staff)
        res = staff.post(
            "/api/documents/",
            {"title": "VIP Return Policy", "category": "refund", "content": "## VIP tier\nVIP members get 60 days."},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        search = staff.get("/api/documents/search/?q=VIP+members+60+days")
        self.assertEqual(search.status_code, 200)
        self.assertTrue(any(r["source"] == "VIP Return Policy" for r in search.data["results"]))
        self.assertTrue(KnowledgeDocument.objects.filter(title="VIP Return Policy").exists())

    def test_dashboard_and_admin_stats(self):
        cust_dash = auth_client(self.asha).get("/api/dashboard/")
        self.assertEqual(cust_dash.status_code, 200)
        adm_stats = auth_client(self.admin).get("/api/admin/stats/")
        self.assertEqual(adm_stats.status_code, 200)
        self.assertIn("kb_chunks", adm_stats.data)
        self.assertIn("approvals", adm_stats.data)
