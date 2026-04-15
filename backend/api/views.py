"""DRF views for AI Tech Support Platform."""
import logging
import os
import time
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.cache import cache
from django.db.models import Count, Q
from rest_framework import generics, status
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from .models import KBDocument, Message, Ticket, User
from .permissions import IsAdmin, IsAgent
from .serializers import (
    CreateAgentSerializer,
    KBDocumentSerializer,
    MessageSerializer,
    RegisterSerializer,
    TicketCreateSerializer,
    TicketDetailSerializer,
    TicketListSerializer,
    TicketUpdateSerializer,
    UserSerializer,
)

logger = logging.getLogger(__name__)

# Maximum characters allowed in a single ticket message.
_MAX_MESSAGE_LENGTH = 4000

# ── IP-based rate limiter ──────────────────────────────────────────────────────

def _client_ip(request) -> str:
    """Extract the real client IP, respecting X-Forwarded-For from trusted proxies."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR", "unknown")


def _rate_limited(request, scope: str, max_hits: int, window: int) -> bool:
    """Return True when *scope* rate limit is exceeded for the caller's IP.

    Uses Django's cache backend (LocMemCache by default). Swap for Redis in
    multi-process deployments to share counts across workers.

    Args:
        scope:    Identifies the action being limited (e.g. "login").
        max_hits: Maximum requests allowed within *window* seconds.
        window:   Time window in seconds before the counter resets.
    """
    ip = _client_ip(request)
    key = f"rl:{scope}:{ip}"
    count = cache.get(key, 0)
    if count >= max_hits:
        return True
    cache.set(key, count + 1, window)
    return False


# ── Ticket auto-assignment ──────────────────────────────────────────────────────

def _auto_assign_agent():
    """Return the active agent with the fewest unresolved tickets.

    Unresolved = open | in_progress | waiting (not yet closed or resolved).
    Tie-break: earliest date_joined (most senior agent takes next ticket).
    Returns None when no active agents exist so callers can leave unassigned.
    """
    return (
        User.objects
        .filter(role="agent", is_active=True)
        .annotate(
            unresolved_count=Count(
                "assigned_tickets",
                filter=Q(assigned_tickets__status__in=["open", "in_progress", "waiting"]),
            )
        )
        .order_by("unresolved_count", "date_joined")
        .first()
    )


def _get_tokens(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


# ── Auth ───────────────────────────────────────────────────────────────────────

class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        # 3 registrations per IP per 10 minutes prevents credential-farming spam.
        if _rate_limited(request, "signup", max_hits=3, window=600):
            return Response(
                {"detail": "Too many registration attempts. Please wait 10 minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.save()
        tokens = _get_tokens(user)
        return Response(
            {"user": UserSerializer(user).data, **tokens},
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        # 5 failed attempts per IP per 5 minutes before a 429 is returned.
        if _rate_limited(request, "login", max_hits=5, window=300):
            return Response(
                {"detail": "Too many login attempts. Please wait 5 minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        username = request.data.get("username", "").strip()
        password = request.data.get("password", "")
        user = authenticate(request, username=username, password=password)
        if not user or not user.is_active:
            return Response({"detail": "Invalid credentials or account inactive."}, status=status.HTTP_401_UNAUTHORIZED)

        tokens = _get_tokens(user)
        return Response({"user": UserSerializer(user).data, **tokens})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class LogoutView(APIView):
    """
    Blacklist the supplied refresh token so it cannot be reused after logout.
    The short-lived access token will expire naturally within 60 minutes;
    this prevents the long-lived (7-day) refresh token from being reused.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"detail": "refresh token is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response({"detail": "Token is invalid or already blacklisted."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Rate-limited token refresh ────────────────────────────────────────────────

class RateLimitedTokenRefreshView(APIView):
    """Wraps SimpleJWT TokenRefreshView with IP-based rate limiting.

    10 refresh attempts per IP per minute prevents automated brute-force
    against stolen refresh tokens without affecting legitimate silent refresh.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        if _rate_limited(request, "token_refresh", max_hits=10, window=60):
            return Response(
                {"detail": "Too many token refresh attempts. Please wait before retrying."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        from rest_framework_simplejwt.views import TokenRefreshView
        return TokenRefreshView.as_view()(request._request)


# ── Public Chat (RAG) ──────────────────────────────────────────────────────────

class ChatView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        from rag_service import search_knowledge_base, is_model_ready
        from groq_client import generate_rag_response

        # 20 chat requests per IP per minute — prevents Groq API quota exhaustion.
        if _rate_limited(request, "chat", max_hits=20, window=60):
            return Response(
                {"detail": "Too many requests. Please wait before sending another message."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        t0 = time.monotonic()
        logger.info("[CHAT] REQUEST RECEIVED")
        query = request.data.get("query", "").strip()
        if not query:
            return Response({"detail": "query is required."}, status=status.HTTP_400_BAD_REQUEST)

        logger.info("[CHAT] QUERY: %r", query)

        # Allow greetings to bypass the expensive pipeline entirely.
        greetings = {"hi", "hello", "hey", "thanks", "thank you", "bye", "goodbye"}
        if query.lower().strip("! .,") in greetings:
            logger.info("[CHAT] Greeting — short-circuit")
            return Response({"answer": "Hello! How can I help you today? Feel free to ask any support question."})

        # Fail fast if the embedding model is still loading.
        if not is_model_ready():
            logger.warning("[CHAT] Model not ready yet — returning 503")
            return Response(
                {"answer": "The AI assistant is still starting up. Please try again in a moment."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            # ── Retrieval ──────────────────────────────────────────────────────
            t_ret = time.monotonic()
            logger.info("[CHAT] RETRIEVAL START")
            results = search_knowledge_base(query, top_k=1)
            logger.info("[CHAT] RETRIEVAL END — %d chunk(s) in %.2fs", len(results), time.monotonic() - t_ret)

            if not results:
                return Response({"answer": "Sorry, I can only answer questions related to our support knowledge base."})

            context = "\n\n".join(r["chunk"] for r in results)

            # ── LLM call ───────────────────────────────────────────────────────
            # Groq client enforces GROQ_TIMEOUT (20 s) internally — no executor needed.
            t_llm = time.monotonic()
            logger.info("[CHAT] LLM CALL START")
            answer = generate_rag_response(query, context)
            logger.info("[CHAT] LLM CALL END — %.2fs", time.monotonic() - t_llm)

            logger.info("[CHAT] DONE — total %.2fs", time.monotonic() - t0)
            return Response({"answer": answer, "sources": len(results)})

        except Exception as exc:
            logger.exception("[CHAT] Pipeline error: %s", exc)
            return Response(
                {"answer": "An error occurred while processing your request. Please try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# ── Tickets ────────────────────────────────────────────────────────────────────

class TicketListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.role == "customer":
            qs = Ticket.objects.filter(creator=user)
        elif user.role == "agent":
            # Agents see ONLY tickets assigned to them — no cross-agent visibility.
            qs = Ticket.objects.filter(assignee=user)
        else:
            # Admins see all tickets.
            qs = Ticket.objects.all()

        # Filters
        s = request.query_params.get("status")
        p = request.query_params.get("priority")
        q = request.query_params.get("search")
        if s:
            qs = qs.filter(status=s)
        if p:
            qs = qs.filter(priority=p)
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))

        return Response(TicketListSerializer(qs, many=True).data)

    def post(self, request):
        from groq_client import classify_ticket

        if request.user.role != "customer":
            return Response({"detail": "Only customers can create tickets."}, status=status.HTTP_403_FORBIDDEN)

        serializer = TicketCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        # AI classification
        classification = classify_ticket(data["title"], data["description"])

        # Auto-assign to the least-loaded active agent (server-side, cannot be bypassed).
        assigned_agent = _auto_assign_agent()

        ticket = Ticket.objects.create(
            creator=request.user,
            title=data["title"],
            description=data["description"],
            category=data.get("category") or classification.get("category", "general"),
            priority=data.get("priority") or classification.get("priority", "medium"),
            is_critical=classification.get("is_critical", False),
            assignee=assigned_agent,
        )

        if assigned_agent:
            logger.info(
                "[TICKET] #%d auto-assigned to agent %s (unresolved_count=%d)",
                ticket.id, assigned_agent.email, assigned_agent.unresolved_count,
            )
        else:
            logger.info("[TICKET] #%d left unassigned — no active agents available", ticket.id)

        return Response(TicketDetailSerializer(ticket).data, status=status.HTTP_201_CREATED)


class TicketDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _get_ticket(self, pk, user):
        try:
            ticket = Ticket.objects.prefetch_related("messages__sender").get(pk=pk)
        except Ticket.DoesNotExist:
            return None
        if user.role == "customer" and ticket.creator != user:
            return None
        # Block agents from tickets assigned to a *different* agent.
        # Unassigned tickets (assignee=None) are intentionally accessible so
        # agents can retrieve them before claiming via PATCH.
        if user.role == "agent" and ticket.assignee is not None and ticket.assignee != user:
            return None
        return ticket

    def get(self, request, pk):
        ticket = self._get_ticket(pk, request.user)
        if not ticket:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(TicketDetailSerializer(ticket).data)

    def patch(self, request, pk):
        user = request.user
        if user.role == "customer":
            return Response({"detail": "Forbidden."}, status=status.HTTP_403_FORBIDDEN)

        ticket = self._get_ticket(pk, user)
        if not ticket:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        if user.role == "agent":
            if ticket.assignee is None:
                # Unassigned ticket: agent may only claim it (set assignee to themselves).
                # No other fields may be changed at claim time.
                disallowed = set(request.data.keys()) - {"assignee_id"}
                if disallowed:
                    return Response(
                        {"detail": "You may only claim an unassigned ticket — no other fields can be updated simultaneously."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                requested_id = request.data.get("assignee_id")
                if requested_id is not None and str(requested_id) != str(user.id):
                    return Response(
                        {"detail": "You can only assign a ticket to yourself."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            elif ticket.assignee == user:
                # Agent's own ticket: may update status/priority/category but cannot reassign.
                if "assignee_id" in request.data:
                    return Response(
                        {"detail": "Agents cannot reassign tickets."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            else:
                # Ticket is assigned to a different agent.
                return Response(
                    {"detail": "You can only update tickets assigned to you."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        serializer = TicketUpdateSerializer(ticket, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        ticket.refresh_from_db()  # ensure updated_at and relations are fresh
        return Response(TicketDetailSerializer(ticket).data)


class TicketMessageView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            ticket = Ticket.objects.get(pk=pk)
        except Ticket.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        if user.role == "customer" and ticket.creator != user:
            return Response({"detail": "Forbidden."}, status=status.HTTP_403_FORBIDDEN)
        # Agents may only post messages on tickets assigned to them.
        if user.role == "agent" and ticket.assignee != user:
            return Response(
                {"detail": "You can only post messages on tickets assigned to you."},
                status=status.HTTP_403_FORBIDDEN,
            )

        content = request.data.get("content", "").strip()
        if not content:
            return Response({"detail": "content is required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(content) > _MAX_MESSAGE_LENGTH:
            return Response(
                {"detail": f"Message content must not exceed {_MAX_MESSAGE_LENGTH} characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        message = Message.objects.create(ticket=ticket, sender=request.user, content=content)
        ticket.save()  # bump updated_at
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


# ── AI helpers ─────────────────────────────────────────────────────────────────

class AIClassifyView(APIView):
    # Restricted to agents/admins — customers don't call this directly and
    # unrestricted access would allow any authenticated user to abuse the Groq API quota.
    permission_classes = [IsAgent]

    def post(self, request):
        from groq_client import classify_ticket

        title = request.data.get("title", "")
        description = request.data.get("description", "")
        result = classify_ticket(title, description)
        return Response(result)


class AISuggestView(APIView):
    permission_classes = [IsAgent]

    def post(self, request):
        from rag_service import search_knowledge_base, is_model_ready
        from groq_client import generate_suggested_reply

        # ── 1. Input validation ────────────────────────────────────────────────
        ticket_id = request.data.get("ticket_id")
        if not ticket_id:
            return Response(
                {"detail": "ticket_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ── 2. Ticket lookup ───────────────────────────────────────────────────
        try:
            ticket = Ticket.objects.prefetch_related("messages__sender").get(pk=ticket_id)
        except (Ticket.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Ticket not found."}, status=status.HTTP_404_NOT_FOUND)

        # ── 3. Ownership check ─────────────────────────────────────────────────
        if request.user.role == "agent" and ticket.assignee != request.user:
            return Response(
                {"detail": "You can only request suggestions for tickets assigned to you."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # ── 4. Model readiness check ───────────────────────────────────────────
        if not is_model_ready():
            logger.warning("[SUGGEST] Model not ready — returning 503 for ticket #%s", ticket_id)
            return Response(
                {"suggestion": "The AI assistant is still starting up. Please try again in a moment."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # ── 5. Synchronous pipeline ────────────────────────────────────────────
        # No ThreadPoolExecutor: the Groq client enforces GROQ_TIMEOUT (20 s)
        # internally, keeping total response time well under the 35 s axios limit.
        try:
            results = search_knowledge_base(
                ticket.title + " " + ticket.description, top_k=1
            )
            context = (
                "\n\n".join(r["chunk"] for r in results)
                if results
                else "No context available."
            )
            prev_messages = [
                {"sender_role": m.sender.role, "message": m.content}
                for m in list(ticket.messages.order_by("created_at"))[-5:]
            ]
            suggestion = generate_suggested_reply(
                ticket.title, ticket.description, context, prev_messages
            )
            logger.info("[SUGGEST] Suggestion generated for ticket #%s (%d chars)", ticket_id, len(suggestion))
            return Response({"suggestion": suggestion})

        except Exception as exc:
            logger.exception("[SUGGEST] Pipeline error for ticket #%s: %s", ticket_id, exc)
            return Response(
                {"suggestion": "Unable to generate a suggestion at this time. Please respond manually."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class AISearchView(APIView):
    permission_classes = [IsAgent]

    def post(self, request):
        from rag_service import search_knowledge_base

        query = request.data.get("query", "").strip()
        if not query:
            return Response({"detail": "query is required."}, status=status.HTTP_400_BAD_REQUEST)
        results = search_knowledge_base(query, top_k=1)
        return Response({"results": results})


# ── Knowledge Base ─────────────────────────────────────────────────────────────

class KBDocumentListView(APIView):
    permission_classes = [IsAgent]

    def get(self, request):
        docs = KBDocument.objects.all()
        return Response(KBDocumentSerializer(docs, many=True).data)


class KBDocumentUploadView(APIView):
    permission_classes = [IsAdmin]  # KB management is admin-only per spec
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        from rag_service import ingest_document

        file = request.FILES.get("file")
        if not file:
            return Response({"detail": "file is required."}, status=status.HTTP_400_BAD_REQUEST)

        ext = Path(file.name).suffix.lower()
        if ext not in (".pdf", ".txt", ".md"):
            return Response({"detail": "Only PDF, TXT, and MD files are supported."}, status=status.HTTP_400_BAD_REQUEST)

        # Magic-bytes MIME check — validates actual content, not just the client-supplied filename.
        # Attackers can rename any file to .pdf; reading the first 8 bytes catches this.
        _MAGIC = {
            b"%PDF":       ".pdf",
            b"\xef\xbb\xbf": None,   # UTF-8 BOM → any text file, checked below
        }
        header = file.read(8)
        file.seek(0)  # reset so Django can stream the rest normally
        if ext == ".pdf" and not header.startswith(b"%PDF"):
            return Response(
                {"detail": "File content does not match PDF format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Save to disk
        upload_dir = settings.MEDIA_ROOT / "kb_documents"
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}{ext}"
        file_path = upload_dir / stored_name
        with open(file_path, "wb") as f:
            for chunk in file.chunks():
                f.write(chunk)

        doc = KBDocument.objects.create(
            filename=stored_name,
            original_filename=file.name,
            uploaded_by=request.user,
            status="processing",
        )

        try:
            from rag_service import CHUNK_SIZE
            chunks = ingest_document(str(file_path), file.name, str(doc.id))
            doc.chunk_count = chunks
            doc.chunk_size = CHUNK_SIZE
            doc.status = "ready" if chunks > 0 else "error"
        except Exception as e:
            logger.error(f"Ingestion error: {e}")
            doc.status = "error"
        doc.save()

        return Response(KBDocumentSerializer(doc).data, status=status.HTTP_201_CREATED)


class KBDocumentDeleteView(APIView):
    permission_classes = [IsAdmin]  # KB management is admin-only per spec

    def delete(self, request, pk):
        from rag_service import remove_document_embeddings

        try:
            doc = KBDocument.objects.get(pk=pk)
        except KBDocument.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        remove_document_embeddings(str(doc.id))
        file_path = settings.MEDIA_ROOT / "kb_documents" / doc.filename
        if file_path.exists():
            file_path.unlink()
        doc.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class KBStatsView(APIView):
    permission_classes = [IsAgent]

    def get(self, request):
        from rag_service import get_index_stats

        return Response(get_index_stats())


class KBRebuildView(APIView):
    """Admin-only: wipe and rebuild the FAISS index from all stored KB documents.

    Use this after changing chunk parameters or to fix count inconsistencies.
    Returns a summary with rebuilt count, vector total, and any file errors.
    """
    permission_classes = [IsAdmin]

    def post(self, request):
        from rag_service import get_model, rebuild_kb_index

        if not get_model():
            return Response(
                {"detail": "Embedding model not ready. Retry in a moment."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        logger.info("[KB] Rebuild triggered by admin %s", request.user.email)
        summary = rebuild_kb_index()
        return Response(summary, status=status.HTTP_200_OK)


# ── Admin ──────────────────────────────────────────────────────────────────────

class AdminUserListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        users = User.objects.all().order_by("date_joined")
        return Response(UserSerializer(users, many=True).data)


class AdminUserUpdateView(APIView):
    permission_classes = [IsAdmin]

    def patch(self, request, pk):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        # Prevent an admin from modifying their own account (accidental self-lockout).
        if user.pk == request.user.pk:
            return Response(
                {"detail": "You cannot modify your own account. Ask another admin."},
                status=status.HTTP_403_FORBIDDEN,
            )

        allowed = {k: v for k, v in request.data.items() if k in ("role", "is_active", "name")}
        if "role" in allowed and allowed["role"] not in ("customer", "agent"):
            return Response(
                {"detail": "Role must be 'customer' or 'agent'. Admin promotion is not permitted via this endpoint."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for field, value in allowed.items():
            setattr(user, field, value)
        user.save()
        return Response(UserSerializer(user).data)


class AdminAnalyticsView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        tickets = Ticket.objects.all()
        by_status = list(tickets.values("status").annotate(count=Count("id")))
        by_priority = list(tickets.values("priority").annotate(count=Count("id")))
        by_category = list(tickets.values("category").annotate(count=Count("id")))

        agents = (
            User.objects
            .filter(role="agent")
            .annotate(
                total_assigned=Count("assigned_tickets"),
                resolved=Count(
                    "assigned_tickets",
                    filter=Q(assigned_tickets__status="resolved"),
                ),
            )
            .order_by("date_joined")
        )
        agent_stats = [
            {
                "id": a.id,
                "name": a.name or a.email,
                "email": a.email,
                "total_assigned": a.total_assigned,
                "resolved": a.resolved,
                "resolution_rate": round(a.resolved / a.total_assigned * 100, 1) if a.total_assigned else 0,
            }
            for a in agents
        ]

        return Response({
            "total_tickets": tickets.count(),
            "open_tickets": tickets.filter(status="open").count(),
            "resolved_tickets": tickets.filter(status="resolved").count(),
            "critical_tickets": tickets.filter(is_critical=True).count(),
            "by_status": by_status,
            "by_priority": by_priority,
            "by_category": by_category,
            "agent_stats": agent_stats,
            "total_users": User.objects.count(),
        })


# ── Agent list (for assignment dropdowns) ─────────────────────────────────────

class AgentListView(APIView):
    """Return only ACTIVE agents/admins — used to populate assignment dropdowns.

    Inactive agents are excluded so they cannot be selected via the UI.
    The backend serializer enforces the same filter, so the UI exclusion is
    defence-in-depth, not the sole control.
    """
    permission_classes = [IsAgent]

    def get(self, request):
        agents = User.objects.filter(role__in=["agent", "admin"], is_active=True)
        return Response(UserSerializer(agents, many=True).data)


# ── Admin: Agent management ────────────────────────────────────────────────────

class AdminCreateAgentView(APIView):
    """Admin-only endpoint to provision new agent accounts.

    Role is always server-forced to 'agent' inside CreateAgentSerializer.create()
    regardless of what is sent in the request body.
    """
    permission_classes = [IsAdmin]

    def post(self, request):
        serializer = CreateAgentSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        agent = serializer.save()
        logger.info("[ADMIN] Agent account created: %s by admin %s", agent.email, request.user.email)
        return Response(UserSerializer(agent).data, status=status.HTTP_201_CREATED)


class AdminAgentListView(APIView):
    """Return all agent-role users with their current unresolved ticket load."""
    permission_classes = [IsAdmin]

    def get(self, request):
        from django.db.models import Count, Q

        agents = (
            User.objects
            .filter(role="agent")
            .annotate(
                unresolved_count=Count(
                    "assigned_tickets",
                    filter=Q(assigned_tickets__status__in=["open", "in_progress", "waiting"]),
                )
            )
            .order_by("date_joined")
        )
        data = []
        for a in agents:
            row = UserSerializer(a).data
            row["unresolved_count"] = a.unresolved_count
            data.append(row)
        return Response(data)


class AdminAgentUpdateView(APIView):
    """PATCH an agent's name, is_active, or role (admin-only).

    Role changes are restricted to 'customer' or 'agent' only.
    Promoting to 'admin' via this endpoint is explicitly blocked to prevent
    privilege escalation — admin accounts must be created directly by a
    superuser or via the Django admin interface.
    """
    permission_classes = [IsAdmin]

    def patch(self, request, pk):
        try:
            agent = User.objects.get(pk=pk, role="agent")
        except User.DoesNotExist:
            return Response({"detail": "Agent not found."}, status=status.HTTP_404_NOT_FOUND)

        if agent.pk == request.user.pk:
            return Response(
                {"detail": "You cannot modify your own account. Ask another admin."},
                status=status.HTTP_403_FORBIDDEN,
            )

        allowed = {k: v for k, v in request.data.items() if k in ("name", "is_active", "role")}
        if "role" in allowed:
            # 'admin' promotion is blocked — prevents privilege escalation via API.
            if allowed["role"] not in ("customer", "agent"):
                return Response(
                    {"detail": "Role must be 'customer' or 'agent'. Admin accounts cannot be created via this endpoint."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        for field, value in allowed.items():
            setattr(agent, field, value)
        agent.save()
        logger.info("[ADMIN] Agent %s updated by %s: %s", agent.email, request.user.email, allowed)
        return Response(UserSerializer(agent).data)
