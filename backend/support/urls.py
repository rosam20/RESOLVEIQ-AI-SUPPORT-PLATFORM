from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import admin_views, views

router = DefaultRouter()
router.register("tickets", views.TicketViewSet, basename="ticket")
router.register("documents", views.DocumentViewSet, basename="document")
router.register("approvals", views.ApprovalViewSet, basename="approval")
router.register("agent-logs", views.AgentLogViewSet, basename="agent-log")

urlpatterns = [
    # JWT Auth
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/register/", views.RegisterView.as_view(), name="register"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/logout/", views.LogoutView.as_view(), name="logout"),
    path("auth/me/", views.MeView.as_view(), name="me"),
    path("me/", views.MeView.as_view(), name="me-alias"),
    # Dashboard
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    # Customer Chat & Refunds
    path("conversations/", views.ConversationListCreate.as_view(), name="conversations"),
    path("conversations/<int:pk>/", views.ConversationDetail.as_view(), name="conversation-detail"),
    path("conversations/<int:pk>/messages/", views.MessageCreate.as_view(), name="message-create"),
    path("refunds/", views.MyRefundList.as_view(), name="my-refunds"),
    # Router (tickets, documents, approvals, agent-logs)
    path("", include(router.urls)),
    # Staff Admin API
    path("admin/refunds/", admin_views.AdminRefundList.as_view(), name="admin-refunds"),
    path("admin/refunds/<int:pk>/decision/", admin_views.AdminRefundDecision.as_view(), name="admin-refund-decision"),
    path("admin/tickets/", admin_views.AdminTicketList.as_view(), name="admin-tickets"),
    path("admin/tickets/<int:pk>/resolve/", admin_views.AdminTicketResolve.as_view(), name="admin-ticket-resolve"),
    path("admin/conversations/", admin_views.AdminConversationList.as_view(), name="admin-conversations"),
    path("admin/conversations/<int:pk>/", admin_views.AdminConversationDetail.as_view(), name="admin-conversation"),
    path("admin/stats/", admin_views.AdminStats.as_view(), name="admin-stats"),
]
