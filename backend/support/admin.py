from django.contrib import admin

from .models import (
    AgentLog,
    Approval,
    Conversation,
    KnowledgeDocument,
    Message,
    RefundRequest,
    Ticket,
)


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "title", "ticket", "updated_at")
    search_fields = ("title", "user__username")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "role", "created_at")
    list_filter = ("role",)


@admin.register(KnowledgeDocument)
class KnowledgeDocumentAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "category", "uploaded_by", "updated_at")
    list_filter = ("category",)
    search_fields = ("title", "content")


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("id", "subject", "user", "category", "priority", "sentiment", "status", "created_at")
    list_filter = ("status", "priority", "category", "sentiment")
    search_fields = ("subject", "description", "user__username")


@admin.register(Approval)
class ApprovalAdmin(admin.ModelAdmin):
    list_display = ("id", "ticket", "action", "status", "requested_by", "reviewed_by", "created_at")
    list_filter = ("status", "action")


@admin.register(RefundRequest)
class RefundRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "user", "reason_category", "amount", "status", "created_at")
    list_filter = ("status", "reason_category")


@admin.register(AgentLog)
class AgentLogAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "tool_name", "step", "latency_ms", "success", "created_at")
    list_filter = ("kind", "success", "tool_name")
