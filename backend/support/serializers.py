from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import (
    AgentLog,
    Approval,
    Conversation,
    KnowledgeDocument,
    Message,
    RefundRequest,
    Ticket,
)

User = get_user_model()


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=80)
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    password = serializers.CharField(min_length=6, write_only=True)

    def validate_username(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Username is required.")
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("That username is already taken.")
        return cleaned


class MessageSerializer(serializers.ModelSerializer):
    """Customers see a concise trace; admins (context full=True) also get thought, arguments & result."""

    trace = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ["id", "role", "content", "citations", "created_at", "trace"]

    def get_trace(self, obj):
        if obj.role != Message.Role.ASSISTANT:
            return []
        full = self.context.get("full", False)
        out = []
        for log in obj.logs.all():
            row = {
                "step": log.step,
                "tool": log.tool_name,
                "kind": log.kind,
                "summary": log.summary,
                "latency_ms": log.latency_ms,
                "success": log.success,
            }
            if full:
                row.update({"thought": log.thought, "arguments": log.arguments, "result": log.result})
            out.append(row)
        return out


class ConversationSerializer(serializers.ModelSerializer):
    message_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Conversation
        fields = ["id", "ticket", "title", "created_at", "updated_at", "message_count"]


class AdminConversationSerializer(serializers.ModelSerializer):
    customer = serializers.CharField(source="user.username", read_only=True)
    message_count = serializers.IntegerField(read_only=True)
    tool_calls = serializers.IntegerField(read_only=True)

    class Meta:
        model = Conversation
        fields = ["id", "customer", "ticket", "title", "created_at", "updated_at", "message_count", "tool_calls"]


class KnowledgeDocumentSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.username", read_only=True, default=None)

    class Meta:
        model = KnowledgeDocument
        fields = [
            "id",
            "title",
            "category",
            "content",
            "uploaded_by",
            "uploaded_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["uploaded_by", "created_at", "updated_at"]


class TicketSerializer(serializers.ModelSerializer):
    customer = serializers.CharField(source="user.username", read_only=True)
    assigned_to_name = serializers.CharField(source="assigned_to.username", read_only=True, default=None)
    order_number = serializers.CharField(source="order.order_number", read_only=True, default=None)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Ticket
        fields = [
            "id",
            "customer",
            "assigned_to",
            "assigned_to_name",
            "order",
            "order_number",
            "conversation",
            "subject",
            "description",
            "category",
            "priority",
            "sentiment",
            "status",
            "status_label",
            "resolution_note",
            "created_at",
            "updated_at",
            "resolved_at",
        ]
        read_only_fields = [
            "user",
            "customer",
            "sentiment",
            "created_at",
            "updated_at",
            "resolved_at",
        ]


class ApprovalSerializer(serializers.ModelSerializer):
    ticket_subject = serializers.CharField(source="ticket.subject", read_only=True)
    ticket_status = serializers.CharField(source="ticket.status", read_only=True)
    requested_by_name = serializers.CharField(source="requested_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True, default=None)

    class Meta:
        model = Approval
        fields = [
            "id",
            "ticket",
            "ticket_subject",
            "ticket_status",
            "requested_by",
            "requested_by_name",
            "action",
            "reason",
            "status",
            "decision_note",
            "reviewed_by",
            "reviewed_by_name",
            "created_at",
            "reviewed_at",
        ]
        read_only_fields = [
            "requested_by",
            "status",
            "reviewed_by",
            "reviewed_at",
            "created_at",
        ]


class RefundSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    items = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = RefundRequest
        fields = [
            "id",
            "order_number",
            "items",
            "reason_category",
            "reason_details",
            "amount",
            "status",
            "status_label",
            "citations",
            "admin_note",
            "created_at",
            "decided_at",
        ]

    def get_items(self, obj):
        return [i.product.name for i in obj.items.all()]


class AdminRefundSerializer(RefundSerializer):
    customer = serializers.CharField(source="user.username", read_only=True)
    decided_by_name = serializers.CharField(source="decided_by.username", read_only=True, default=None)

    class Meta(RefundSerializer.Meta):
        fields = RefundSerializer.Meta.fields + ["customer", "conversation", "decided_by_name"]


class AgentLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True, default=None)
    ticket_subject = serializers.CharField(source="ticket.subject", read_only=True, default=None)

    class Meta:
        model = AgentLog
        fields = [
            "id",
            "conversation",
            "message",
            "ticket",
            "ticket_subject",
            "actor",
            "actor_name",
            "step",
            "kind",
            "tool_name",
            "thought",
            "arguments",
            "result",
            "summary",
            "latency_ms",
            "success",
            "created_at",
        ]
