from django.core.management.base import BaseCommand

from agent import rag


class Command(BaseCommand):
    help = "Ingest markdown policy files and database KnowledgeDocuments into the RAG index."

    def handle(self, *args, **options):
        stats = rag.ingest()
        self.stdout.write(
            self.style.SUCCESS(
                f"RAG index updated: +{stats['added']} added, ~{stats['updated']} updated, "
                f"{stats['unchanged']} unchanged, -{stats['removed']} removed "
                f"(total {rag.chunk_count()} chunks)."
            )
        )
