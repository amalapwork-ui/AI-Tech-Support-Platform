from django.urls import path
from . import views

urlpatterns = [
    # Auth
    path("signup/", views.SignupView.as_view(), name="signup"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("me/", views.MeView.as_view(), name="me"),
    # Silent token refresh — rate-limited to 10/min per IP.
    # ROTATE_REFRESH_TOKENS=True means a fresh refresh token is returned too.
    path("token/refresh/", views.RateLimitedTokenRefreshView.as_view(), name="token_refresh"),

    # Public RAG chat
    path("chat/", views.ChatView.as_view(), name="chat"),

    # Tickets
    path("tickets/", views.TicketListCreateView.as_view(), name="ticket-list-create"),
    path("tickets/<int:pk>/", views.TicketDetailView.as_view(), name="ticket-detail"),
    path("tickets/<int:pk>/messages/", views.TicketMessageView.as_view(), name="ticket-messages"),

    # AI helpers
    path("ai/classify/", views.AIClassifyView.as_view(), name="ai-classify"),
    path("ai/suggest/", views.AISuggestView.as_view(), name="ai-suggest"),
    path("ai/search/", views.AISearchView.as_view(), name="ai-search"),

    # Knowledge base
    path("kb/", views.KBDocumentListView.as_view(), name="kb-list"),
    path("kb/upload/", views.KBDocumentUploadView.as_view(), name="kb-upload"),
    path("kb/stats/", views.KBStatsView.as_view(), name="kb-stats"),
    path("kb/rebuild/", views.KBRebuildView.as_view(), name="kb-rebuild"),
    path("kb/<int:pk>/", views.KBDocumentDeleteView.as_view(), name="kb-delete"),

    # Admin — general user management
    path("admin/users/", views.AdminUserListView.as_view(), name="admin-users"),
    path("admin/users/<int:pk>/", views.AdminUserUpdateView.as_view(), name="admin-user-update"),
    path("admin/analytics/", views.AdminAnalyticsView.as_view(), name="admin-analytics"),

    # Admin — agent management (create, list with load, update)
    path("admin/create-agent/", views.AdminCreateAgentView.as_view(), name="admin-create-agent"),
    path("admin/agents/", views.AdminAgentListView.as_view(), name="admin-agent-list"),
    path("admin/agents/<int:pk>/", views.AdminAgentUpdateView.as_view(), name="admin-agent-update"),

    # Agents for assignment dropdowns
    path("agents/", views.AgentListView.as_view(), name="agent-list"),
]
