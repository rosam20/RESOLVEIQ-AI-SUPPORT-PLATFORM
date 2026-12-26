from django.test import TestCase

from agent import rag
from support.models import KnowledgeDocument

from .helpers import load_demo


class HybridRAGTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.asha, _, _, cls.staff = load_demo()

    def test_policy_search_hits_refund_timeline(self):
        hits = rag.search("How long does a refund take after approval?")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["source"], "Refund Policy")

    def test_policy_search_hits_subscription_doc(self):
        hits = rag.search("payment deducted but subscription inactive")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["source"], "Subscription Policy")

    def test_policy_search_hits_account_access_doc(self):
        hits = rag.search("how to reset login password locked account")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["source"], "Account Access Guide")

    def test_ui_managed_kb_doc_syncs_and_removes_live(self):
        doc = KnowledgeDocument.objects.create(
            title="Festive Exchange Policy",
            category="refund",
            content="## Diwali extended window\nOrders placed during Diwali get 40-day exchanges.",
            uploaded_by=self.staff,
        )
        rag.sync_knowledge_document(doc)
        hits = rag.search("Diwali extended exchange window")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["source"], "Festive Exchange Policy")
        self.assertEqual(hits[0]["origin"], "database")

        rag.remove_knowledge_document(doc.id)
        doc.delete()
        hits_after = rag.search("Diwali extended exchange window")
        self.assertFalse(any(h["source"] == "Festive Exchange Policy" for h in hits_after))

    def test_off_topic_query_returns_empty(self):
        hits = rag.search("who won the cricket world cup finals")
        self.assertEqual(hits, [])

    def test_incremental_ingest_skips_unchanged(self):
        stats = rag.ingest()
        self.assertEqual(stats["added"], 0)
        self.assertEqual(stats["updated"], 0)
        self.assertGreater(stats["unchanged"], 0)
