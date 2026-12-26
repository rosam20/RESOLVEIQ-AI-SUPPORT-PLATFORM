"""Customer & shared REST API views: JWT auth, chat, tickets, refunds, approvals, knowledge, dashboard."""
import logging

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from agent import rag
from agent.runner import run_agent

from .classifier import classify_ticket
from .models import (
    AgentLog,
    Approval,
    Conversation,
    KnowledgeDocument,
    Message,
    RefundRequest,
    Ticket,
)
from .serializers import (
    AgentLogSerializer,
    ApprovalSerializer,
    ConversationSerializer,
    KnowledgeDocumentSerializer,
    MessageSerializer,
    RefundSerializer,
    RegisterSerializer,
    TicketSerializer,
)
from .services import DecisionError, decide_approval, normalize_priority

logger = logging.getLogger(__name__)
User = get_user_model()


def _user_payload(user):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "llm_provider": settings.LLM_PROVIDER,
        "embedding_backend": settings.EMBEDDING_BACKEND,
        "demo_mode": settings.LLM_PROVIDER == "mock",
    }


def _issue_tokens(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


# ------------------------------------------------------------------------- Auth
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        identifier = str(request.data.get("username") or request.data.get("email") or "").strip()
        password = str(request.data.get("password", ""))
        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            match = User.objects.filter(email__iexact=identifier).first()
            if match:
                user = authenticate(request, username=match.username, password=password)
        if user is None:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({**_issue_tokens(user), "user": _user_payload(user)})


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        user = User.objects.create_user(
            username=data["username"],
            email=data.get("email", ""),
            first_name=data.get("first_name", ""),
            password=data["password"],
        )
        return Response({**_issue_tokens(user), "user": _user_payload(user)}, status=status.HTTP_201_CREATED)


class LogoutView(APIView):
    def post(self, request):
        refresh_token = request.data.get("refresh")
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except TokenError:
                pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(_user_payload(request.user))


# ---------------------------------------------------------------- Conversations
class ConversationListCreate(generics.ListCreateAPIView):
    serializer_class = ConversationSerializer

    def get_queryset(self):
        return (
            Conversation.objects.filter(user=self.request.user)
            .annotate(message_count=Count("messages"))
            .order_by("-updated_at")[:50]
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ConversationDetail(APIView):
    def get(self, request, pk):
        conversation = get_object_or_404(Conversation, pk=pk, user=request.user)
        messages = conversation.messages.prefetch_related("logs")
        return Response(
            {
                **ConversationSerializer(conversation).data,
                "messages": MessageSerializer(messages, many=True).data,
            }
        )

    def delete(self, request, pk):
        get_object_or_404(Conversation, pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _persist_agent_turn(user, conversation, user_text, ticket=None):
    """Shared helper: save user message, run agent loop outside DB transaction, persist reply & logs."""
    history = list(
        conversation.messages.order_by("-created_at", "-id")
        .values_list("role", "content")[: settings.AGENT_HISTORY_MESSAGES]
    )[::-1]
    user_message = Message.objects.create(conversation=conversation, role=Message.Role.USER, content=user_text)
    if not conversation.title:
        conversation.title = user_text[:70]
        conversation.save(update_fields=["title", "updated_at"])

    result = run_agent(user, conversation, user_text, history, ticket=ticket)

    with transaction.atomic():
        assistant = Message.objects.create(
            conversation=conversation,
            role=Message.Role.ASSISTANT,
            content=result.reply,
            citations=result.citations,
        )
        AgentLog.objects.bulk_create(
            [
                AgentLog(
                    conversation=conversation,
                    message=assistant,
                    ticket=ticket,
                    actor=user,
                    step=s.step,
                    kind=s.kind,
                    tool_name=s.tool_name,
                    thought=s.thought,
                    arguments=s.arguments,
                    result=s.result,
                    summary=s.summary,
                    latency_ms=s.latency_ms,
                    success=s.kind != AgentLog.Kind.ERROR,
                )
                for s in result.steps
            ]
        )
        Conversation.objects.filter(pk=conversation.pk).update(updated_at=assistant.created_at)

    assistant = Message.objects.prefetch_related("logs").get(pk=assistant.pk)
    refund = RefundRequest.objects.filter(pk=result.refund_id, user=user).first() if result.refund_id else None
    created_ticket = (
        Ticket.objects.filter(pk=result.ticket_id, user=user).first() if result.ticket_id else None
    )
    approval = Approval.objects.filter(pk=result.approval_id).first() if result.approval_id else None
    return user_message, assistant, refund, created_ticket, approval, result


class MessageCreate(APIView):
    """POST a customer message, execute the tool-calling AI agent, return reply + trace."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat"

    def post(self, request, pk):
        conversation = get_object_or_404(Conversation, pk=pk, user=request.user)
        content = str(request.data.get("content", "")).strip()
        if not content:
            return Response({"detail": "Message cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
        if len(content) > settings.CHAT_MESSAGE_MAX_CHARS:
            return Response(
                {"detail": f"Message is too long (max {settings.CHAT_MESSAGE_MAX_CHARS} characters)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user_message, assistant, refund, ticket, approval, result = _persist_agent_turn(
            request.user, conversation, content, ticket=conversation.ticket
        )
        return Response(
            {
                "user_message": MessageSerializer(user_message).data,
                "assistant_message": MessageSerializer(assistant).data,
                "refund": RefundSerializer(refund).data if refund else None,
                "ticket": TicketSerializer(ticket).data if ticket else None,
                "approval": ApprovalSerializer(approval).data if approval else None,
                "fallback_used": result.fallback_used,
            },
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------- Tickets
class TicketViewSet(viewsets.ModelViewSet):
    serializer_class = TicketSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Ticket.objects.select_related("user", "assigned_to", "order").order_by("-updated_at")
        if not self.request.user.is_staff:
            qs = qs.filter(user=self.request.user)
        wanted_status = self.request.query_params.get("status", "").strip().lower()
        if wanted_status in Ticket.Status.values:
            qs = qs.filter(status=wanted_status)
        wanted_cat = self.request.query_params.get("category", "").strip().lower()
        if wanted_cat in Ticket.Category.values:
            qs = qs.filter(category=wanted_cat)
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())[:100]
        return Response(self.get_serializer(queryset, many=True).data)

    def perform_create(self, serializer):
        subject = serializer.validated_data.get("subject", "")
        description = serializer.validated_data.get("description", "")
        info = classify_ticket(f"{subject} {description}")
        raw_priority = self.request.data.get("priority")
        priority = normalize_priority(raw_priority) if raw_priority else info["priority"]
        category = serializer.validated_data.get("category") or info["category"]
        if category == Ticket.Category.OTHER and info["category"] != "other":
            category = info["category"]
        serializer.save(
            user=self.request.user,
            category=category,
            priority=priority,
            sentiment=info["sentiment"],
        )

    @action(detail=True, methods=["post"])
    def classify(self, request, pk=None):
        ticket = self.get_object()
        info = classify_ticket(f"{ticket.subject} {ticket.description}")
        ticket.category = info["category"]
        ticket.priority = info["priority"]
        ticket.sentiment = info["sentiment"]
        ticket.save(update_fields=["category", "priority", "sentiment", "updated_at"])
        AgentLog.objects.create(
            ticket=ticket,
            actor=request.user,
            kind=AgentLog.Kind.TOOL,
            tool_name="classify_ticket",
            arguments={"ticket_id": ticket.id},
            result=info,
            summary=f"Classified as {info['category']} ({info['priority']} priority, {info['sentiment']})",
            success=True,
        )
        return Response({"classification": info, "ticket": TicketSerializer(ticket).data})

    @action(detail=True, methods=["post"], url_path="ask-ai")
    def ask_ai(self, request, pk=None):
        ticket = self.get_object()
        question = str(request.data.get("question") or ticket.description or ticket.subject).strip()
        if not question:
            return Response({"detail": "question is required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(question) > settings.CHAT_MESSAGE_MAX_CHARS:
            return Response(
                {"detail": f"question must be {settings.CHAT_MESSAGE_MAX_CHARS} characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update ticket classification immediately
        info = classify_ticket(f"{ticket.subject} {ticket.description} {question}")
        ticket.category = info["category"]
        ticket.priority = info["priority"]
        ticket.sentiment = info["sentiment"]
        ticket.save(update_fields=["category", "priority", "sentiment", "updated_at"])

        conversation, _ = Conversation.objects.get_or_create(
            ticket=ticket,
            user=ticket.user,
            defaults={"title": f"Ticket #{ticket.id}: {ticket.subject[:50]}"},
        )
        _, assistant, refund, _, approval, result = _persist_agent_turn(
            request.user, conversation, question, ticket=ticket
        )

        # Escalation approval check from ResolveIQ: high-priority or fallback triggers human approval
        if (info["priority"] == Ticket.Priority.HIGH or result.fallback_used) and not approval:
            from .services import request_escalation_approval

            approval, _ = request_escalation_approval(
                request.user,
                ticket,
                action="escalate_ticket",
                reason="High priority issue or insufficient policy evidence detected by AI assistant.",
                conversation=conversation,
            )

        ticket.refresh_from_db()
        return Response(
            {
                "answer": result.reply,
                "provider": result.provider,
                "classification": info,
                "citations": result.citations,
                "trace": MessageSerializer(assistant).data["trace"],
                "approval_id": approval.id if approval else None,
                "refund_id": refund.id if refund else None,
                "conversation_id": conversation.id,
                "ticket": TicketSerializer(ticket).data,
            }
        )

    @action(detail=True, methods=["get"])
    def messages(self, request, pk=None):
        ticket = self.get_object()
        msgs = (
            Message.objects.filter(conversation__ticket=ticket)
            .prefetch_related("logs")
            .order_by("created_at", "id")
        )
        return Response(MessageSerializer(msgs, many=True, context={"full": request.user.is_staff}).data)

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        if not request.user.is_staff:
            raise PermissionDenied("Staff only.")
        ticket = self.get_object()
        if ticket.status == Ticket.Status.RESOLVED:
            return Response({"detail": "Ticket is already resolved."}, status=status.HTTP_409_CONFLICT)
        ticket.status = Ticket.Status.RESOLVED
        ticket.resolution_note = str(request.data.get("note", ""))[:1000]
        ticket.resolved_at = timezone.now()
        ticket.save(update_fields=["status", "resolution_note", "resolved_at", "updated_at"])
        return Response(TicketSerializer(ticket).data)


# ---------------------------------------------------------- Knowledge Documents
class DocumentViewSet(viewsets.ModelViewSet):
    """Staff-managed knowledge base documents; saving or deleting syncs RAG chunks instantly."""

    serializer_class = KnowledgeDocumentSerializer

    def get_queryset(self):
        if not self.request.user.is_staff:
            return KnowledgeDocument.objects.none()
        qs = KnowledgeDocument.objects.select_related("uploaded_by").order_by("-updated_at")
        q = self.request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(content__icontains=q))
        return qs

    def perform_create(self, serializer):
        if not self.request.user.is_staff:
            raise PermissionDenied("Staff only.")
        doc = serializer.save(uploaded_by=self.request.user)
        rag.sync_knowledge_document(doc)

    def perform_update(self, serializer):
        if not self.request.user.is_staff:
            raise PermissionDenied("Staff only.")
        doc = serializer.save()
        rag.sync_knowledge_document(doc)

    def perform_destroy(self, instance):
        if not self.request.user.is_staff:
            raise PermissionDenied("Staff only.")
        doc_id = instance.id
        instance.delete()
        rag.remove_knowledge_document(doc_id)

    @action(detail=False, methods=["post"])
    def reindex(self, request):
        if not request.user.is_staff:
            raise PermissionDenied("Staff only.")
        stats = rag.ingest()
        return Response({"status": "ok", "stats": stats})

    @action(detail=False, methods=["get"])
    def search(self, request):
        if not request.user.is_staff:
            raise PermissionDenied("Staff only.")
        query = request.query_params.get("q", "").strip()
        if not query:
            return Response({"results": []})
        return Response({"results": rag.search(query)})


# -------------------------------------------------------------------- Approvals
class ApprovalViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ApprovalSerializer

    def get_queryset(self):
        qs = Approval.objects.select_related("ticket", "requested_by", "reviewed_by").order_by("-created_at")
        if not self.request.user.is_staff:
            qs = qs.filter(requested_by=self.request.user)
        wanted = self.request.query_params.get("status", "").strip().lower()
        if wanted in Approval.Status.values:
            qs = qs.filter(status=wanted)
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())[:100]
        return Response(self.get_serializer(queryset, many=True).data)

    @action(detail=True, methods=["post"])
    def decision(self, request, pk=None):
        if not request.user.is_staff:
            return Response({"detail": "Staff only."}, status=status.HTTP_403_FORBIDDEN)
        try:
            approval = decide_approval(
                pk, request.user, request.data.get("decision"), request.data.get("note", "")
            )
        except DecisionError as exc:
            msg = str(exc)
            code = status.HTTP_404_NOT_FOUND if "not found" in msg.lower() else status.HTTP_400_BAD_REQUEST
            return Response({"detail": msg}, status=code)
        approval = Approval.objects.select_related("ticket", "requested_by", "reviewed_by").get(pk=approval.pk)
        return Response(ApprovalSerializer(approval).data)


# -------------------------------------------------------------------- Own lists
class MyRefundList(generics.ListAPIView):
    serializer_class = RefundSerializer

    def get_queryset(self):
        return (
            RefundRequest.objects.filter(user=self.request.user)
            .select_related("order")
            .prefetch_related("items__product")[:50]
        )


class AgentLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AgentLogSerializer

    def get_queryset(self):
        qs = AgentLog.objects.select_related("actor", "ticket", "conversation").order_by("-created_at")
        if not self.request.user.is_staff:
            qs = qs.filter(Q(ticket__user=self.request.user) | Q(conversation__user=self.request.user)).distinct()
        kind = self.request.query_params.get("kind", "").strip().lower()
        if kind in AgentLog.Kind.values:
            qs = qs.filter(kind=kind)
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())[:150]
        return Response(self.get_serializer(queryset, many=True).data)


# -------------------------------------------------------------------- Dashboard
class DashboardView(APIView):
    def get(self, request):
        user = request.user
        if user.is_staff:
            t_qs = Ticket.objects.all()
            r_qs = RefundRequest.objects.all()
            a_qs = Approval.objects.all()
            conv_count = Conversation.objects.count()
            from store.models import Order

            order_count = Order.objects.count()
        else:
            t_qs = Ticket.objects.filter(user=user)
            r_qs = RefundRequest.objects.filter(user=user)
            a_qs = Approval.objects.filter(requested_by=user)
            conv_count = Conversation.objects.filter(user=user).count()
            from store.models import Order

            order_count = Order.objects.filter(customer=user).count()

        statuses = {x["status"]: x["count"] for x in t_qs.values("status").annotate(count=Count("id"))}
        categories = list(t_qs.values("category").annotate(count=Count("id")).order_by("-count"))
        return Response(
            {
                "is_staff": user.is_staff,
                "llm_provider": settings.LLM_PROVIDER,
                "embedding_backend": settings.EMBEDDING_BACKEND,
                "orders": order_count,
                "conversations": conv_count,
                "total_tickets": t_qs.count(),
                "open_tickets": sum(v for k, v in statuses.items() if k != Ticket.Status.RESOLVED),
                "pending_refunds": r_qs.filter(status=RefundRequest.Status.PENDING).count(),
                "pending_approvals": a_qs.filter(status=Approval.Status.PENDING).count(),
                "statuses": statuses,
                "categories": categories,
                "kb_chunks": rag.chunk_count(),
                "kb_documents": KnowledgeDocument.objects.count(),
            }
        )
