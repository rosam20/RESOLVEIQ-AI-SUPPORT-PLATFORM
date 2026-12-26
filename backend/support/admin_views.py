"""Staff-only API: refund approvals, ticket queue, conversation transcripts, telemetry stats."""
from django.conf import settings
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from agent import rag

from .models import AgentLog, Approval, Conversation, KnowledgeDocument, Message, RefundRequest, Ticket
from .serializers import (
    AdminConversationSerializer,
    AdminRefundSerializer,
    MessageSerializer,
    TicketSerializer,
)
from .services import DecisionError, decide_refund


class AdminRefundList(generics.ListAPIView):
    permission_classes = [IsAdminUser]
    serializer_class = AdminRefundSerializer

    def get_queryset(self):
        qs = (
            RefundRequest.objects.select_related("order", "user", "decided_by")
            .prefetch_related("items__product")
            .order_by("-created_at")
        )
        wanted = self.request.query_params.get("status", "").strip().upper()
        if wanted in RefundRequest.Status.values:
            qs = qs.filter(status=wanted)
        return qs[:100]


class AdminRefundDecision(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        try:
            refund = decide_refund(pk, request.user, request.data.get("decision"), request.data.get("note", ""))
        except DecisionError as exc:
            msg = str(exc)
            code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_409_CONFLICT
            if "decision must" in msg or "add a note" in msg:
                code = status.HTTP_400_BAD_REQUEST
            return Response({"detail": msg}, status=code)
        refund = (
            RefundRequest.objects.select_related("order", "user", "decided_by")
            .prefetch_related("items__product")
            .get(pk=refund.pk)
        )
        return Response(AdminRefundSerializer(refund).data)


class AdminTicketList(generics.ListAPIView):
    permission_classes = [IsAdminUser]
    serializer_class = TicketSerializer

    def get_queryset(self):
        qs = Ticket.objects.select_related("user", "assigned_to", "order").order_by("-updated_at")
        wanted = self.request.query_params.get("status", "").strip().lower()
        if wanted in Ticket.Status.values:
            qs = qs.filter(status=wanted)
        return qs[:100]


class AdminTicketResolve(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        ticket = get_object_or_404(Ticket, pk=pk)
        if ticket.status == Ticket.Status.RESOLVED:
            return Response({"detail": "Ticket is already resolved."}, status=status.HTTP_409_CONFLICT)
        ticket.status = Ticket.Status.RESOLVED
        ticket.resolution_note = str(request.data.get("note", ""))[:1000]
        ticket.resolved_at = timezone.now()
        ticket.save(update_fields=["status", "resolution_note", "resolved_at", "updated_at"])
        return Response(TicketSerializer(ticket).data)


class AdminConversationList(generics.ListAPIView):
    permission_classes = [IsAdminUser]
    serializer_class = AdminConversationSerializer

    def get_queryset(self):
        return (
            Conversation.objects.select_related("user")
            .annotate(
                message_count=Count("messages", distinct=True),
                tool_calls=Count("logs", distinct=True),
            )
            .order_by("-updated_at")[:100]
        )


class AdminConversationDetail(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, pk):
        conversation = get_object_or_404(Conversation.objects.select_related("user"), pk=pk)
        messages = conversation.messages.prefetch_related("logs")
        return Response(
            {
                "id": conversation.id,
                "customer": conversation.user.username,
                "title": conversation.title,
                "messages": MessageSerializer(messages, many=True, context={"full": True}).data,
            }
        )


class AdminStats(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        logs = AgentLog.objects.all()
        refund_counts = dict(RefundRequest.objects.values_list("status").annotate(n=Count("id")))
        ticket_counts = dict(Ticket.objects.values_list("status").annotate(n=Count("id")))
        approval_counts = dict(Approval.objects.values_list("status").annotate(n=Count("id")))
        categories = list(
            Ticket.objects.values("category").annotate(count=Count("id")).order_by("-count")
        )
        return Response(
            {
                "llm_provider": settings.LLM_PROVIDER,
                "embedding_backend": settings.EMBEDDING_BACKEND,
                "conversations": Conversation.objects.count(),
                "messages": Message.objects.count(),
                "tool_calls": logs.filter(kind=AgentLog.Kind.TOOL).count(),
                "fallbacks": logs.filter(kind=AgentLog.Kind.FALLBACK).count(),
                "tool_errors": logs.filter(kind=AgentLog.Kind.ERROR).count(),
                "avg_step_latency_ms": round(logs.aggregate(a=Avg("latency_ms"))["a"] or 0),
                "kb_chunks": rag.chunk_count(),
                "kb_documents": KnowledgeDocument.objects.count(),
                "refunds": {s: refund_counts.get(s, 0) for s in RefundRequest.Status.values},
                "approvals": {s: approval_counts.get(s, 0) for s in Approval.Status.values},
                "tickets": {s: ticket_counts.get(s, 0) for s in Ticket.Status.values},
                "categories": categories,
                "tool_usage": list(
                    logs.exclude(tool_name="")
                    .values("tool_name")
                    .annotate(count=Count("id"))
                    .order_by("-count")
                ),
            }
        )
