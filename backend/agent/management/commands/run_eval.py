"""Run the unified 31-scenario evaluation suite inside rolled-back transactions.

    python manage.py run_eval
    python manage.py run_eval --verbose
    python manage.py run_eval --only refund
"""
import re
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from agent import rag
from agent.eval_cases import CASES
from agent.runner import run_agent
from store.demo_data import seed_demo_data
from support.models import Approval, RefundRequest, Ticket


class _Rollback(Exception):
    pass


def check_case(case, result, refunds_before, tickets_before):
    failures = []
    reply = result.reply
    used = [s.tool_name for s in result.steps]
    new_refunds = RefundRequest.objects.exclude(pk__in=refunds_before)
    new_tickets = Ticket.objects.exclude(pk__in=tickets_before)

    if "refund" in case and bool(new_refunds.exists()) != case["refund"]:
        failures.append(f"expected refund={case['refund']}, got {new_refunds.exists()}")
    if "amount" in case:
        got = [str(r.amount) for r in new_refunds]
        if case["amount"] not in got:
            failures.append(f"expected refund amount {case['amount']}, got {got or 'no refund'}")
    if "ticket" in case and bool(new_tickets.exists()) != case["ticket"]:
        failures.append(f"expected ticket={case['ticket']}, got {new_tickets.exists()}")
    if "priority" in case and case["priority"] not in [t.priority for t in new_tickets]:
        failures.append(f"expected a {case['priority']}-priority ticket")
    for name in case.get("tools", []):
        if name not in used:
            failures.append(f"expected tool {name} to be called (used: {used})")
    for name in case.get("no_tools", []):
        if name in used:
            failures.append(f"tool {name} should not have been called")
    for pattern in case.get("says", []):
        if not re.search(pattern, reply, re.I | re.S):
            failures.append(f"reply should match /{pattern}/")
    for pattern in case.get("never", []):
        if re.search(pattern, reply, re.I | re.S):
            failures.append(f"reply must not match /{pattern}/")
    if result.fallback_used:
        failures.append("automatic human hand-off was triggered (model/tool failure)")
    return failures


class Command(BaseCommand):
    help = "Run the ResolveIQ agent evaluation scenarios and report pass rate."

    def add_arguments(self, parser):
        parser.add_argument("--verbose", action="store_true")
        parser.add_argument("--only", default="", help="Only run cases whose name contains this text.")

    def handle(self, *args, **options):
        seed_demo_data()
        rag.ingest()
        user = get_user_model().objects.get(username="asha")
        cases = [c for c in CASES if options["only"].lower() in c["name"].lower()]
        if not cases:
            raise CommandError("No cases match --only.")

        self.stdout.write(f"Provider: {settings.LLM_PROVIDER}   Cases: {len(cases)}\n")
        passed, started = 0, time.perf_counter()
        for case in cases:
            failures, reply = [], ""
            try:
                with transaction.atomic():
                    Approval.objects.filter(requested_by=user).delete()
                    RefundRequest.objects.filter(user=user).delete()
                    Ticket.objects.filter(user=user).delete()
                    refunds_before = list(RefundRequest.objects.values_list("pk", flat=True))
                    tickets_before = list(Ticket.objects.values_list("pk", flat=True))
                    history, result = [], None
                    for turn in case["turns"]:
                        result = run_agent(user, None, turn, history)
                        history += [("user", turn), ("assistant", result.reply)]
                    reply = result.reply
                    failures = check_case(case, result, refunds_before, tickets_before)
                    raise _Rollback
            except _Rollback:
                pass
            ok = not failures
            passed += ok
            mark = self.style.SUCCESS("PASS") if ok else self.style.ERROR("FAIL")
            self.stdout.write(f"  {mark}  {case['name']}")
            if options["verbose"] or not ok:
                for message in failures:
                    self.stdout.write(self.style.WARNING(f"        - {message}"))
                self.stdout.write(f"        reply: {reply[:240]!r}")

        rate = passed / len(cases)
        elapsed = time.perf_counter() - started
        self.stdout.write(f"\nScore: {passed}/{len(cases)} = {rate:.0%}   ({elapsed:.2f}s)")
        if passed != len(cases):
            raise CommandError(f"{len(cases) - passed} scenario(s) failed.")
