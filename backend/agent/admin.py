from django.contrib import admin

from .models import PolicyChunk


@admin.register(PolicyChunk)
class PolicyChunkAdmin(admin.ModelAdmin):
    list_display = ("source", "title", "heading", "origin", "embedder", "updated_at")
    list_filter = ("origin", "embedder", "source")
    search_fields = ("title", "heading", "text")
