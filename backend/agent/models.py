from django.db import models


class PolicyChunk(models.Model):
    """One indexed section from either knowledge/policies/*.md OR a UI-managed KnowledgeDocument."""

    source = models.CharField(max_length=100)       # e.g. "refund_policy" or "kb_doc_12"
    title = models.CharField(max_length=180)        # document title
    heading = models.CharField(max_length=200)      # section heading
    text = models.TextField()
    embedding = models.JSONField(default=list)
    embedder = models.CharField(max_length=80)
    content_hash = models.CharField(max_length=64)
    origin = models.CharField(max_length=16, default="file")  # "file" | "database"
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("source", "heading")]
        ordering = ["source", "id"]
        indexes = [models.Index(fields=["embedder", "origin"])]

    def __str__(self):
        return f"{self.title} > {self.heading}"
