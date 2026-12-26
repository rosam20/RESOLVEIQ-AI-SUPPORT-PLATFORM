from django.core.management.base import BaseCommand

from agent import rag
from store.demo_data import ADMIN_PASSWORD, CUSTOMER_PASSWORD, seed_demo_data


class Command(BaseCommand):
    help = "Create ResolveIQ demo users, products, orders, sample tickets, and build the RAG policy index."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Reset demo customers' orders, conversations, tickets, approvals, and refunds first.",
        )

    def handle(self, *args, **options):
        info = seed_demo_data(reset=options["reset"])
        stats = rag.ingest()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {info['products']} products, {info['orders_created']} new orders, "
                f"demo users ({', '.join(info['customers'])} / {info['staff']})."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"RAG index synced: +{stats['added']} added, ~{stats['updated']} updated, "
                f"{stats['unchanged']} unchanged, -{stats['removed']} removed."
            )
        )
        self.stdout.write(f"  Customer logins : asha / {CUSTOMER_PASSWORD},  ravi / {CUSTOMER_PASSWORD}")
        self.stdout.write(f"  Staff / Admin   : staff / {ADMIN_PASSWORD},  admin / {ADMIN_PASSWORD}")
