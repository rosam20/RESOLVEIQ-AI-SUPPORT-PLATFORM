from io import StringIO

from django.core.management import call_command
from django.test import TestCase


class ManagementCommandTests(TestCase):
    def test_seed_demo_is_idempotent(self):
        call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", stdout=StringIO())

    def test_ingest_policies_command(self):
        out = StringIO()
        call_command("ingest_policies", stdout=out)
        self.assertIn("RAG index updated", out.getvalue())

    def test_run_eval_passes_all_scenarios(self):
        out = StringIO()
        call_command("run_eval", stdout=out)
        self.assertIn("= 100%", out.getvalue())
