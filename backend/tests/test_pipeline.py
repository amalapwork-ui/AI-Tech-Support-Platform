"""
Pipeline integration test suite — AI Tech Support Platform.

Tests (in order):
  STEP 1 — Auth validation     : login → token → /api/me/ → 200
  STEP 2 — KB search           : search "employee" → ≥1 result < 2 s
  STEP 3 — RAG retrieval       : search "leave policy" → chunks > 0
  STEP 4 — AI suggestion       : suggest for "system overheating" ticket
  STEP 5 — API health          : /api/chat/, /api/ai/suggest/, /api/ai/search/ → 200

Run:
    cd backend
    pytest tests/test_pipeline.py -v -s
"""
import time
from unittest.mock import patch, MagicMock, Mock

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from api.models import Ticket, KBDocument

User = get_user_model()

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _token(user):
    """Return a fresh Bearer token string for *user*."""
    return str(RefreshToken.for_user(user).access_token)


def _auth_client(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {_token(user)}")
    return c


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        username="pip_admin", email="pip_admin@test.com",
        password="Test@1234!", role="admin", is_staff=True, is_superuser=True,
    )


@pytest.fixture
def agent_user(db):
    return User.objects.create_user(
        username="pip_agent", email="pip_agent@test.com",
        password="Test@1234!", role="agent",
    )


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        username="pip_customer", email="pip_customer@test.com",
        password="Test@1234!", role="customer",
    )


@pytest.fixture
def assigned_ticket(db, agent_user, customer_user):
    """Ticket assigned to agent_user — required for AI suggest ownership check."""
    return Ticket.objects.create(
        creator=customer_user,
        assignee=agent_user,
        title="The system is overheating",
        description="The laptop fan runs at full speed and the machine becomes very hot. "
                    "Performance drops after 15 minutes of use.",
        priority="high",
        category="infrastructure",
    )


@pytest.fixture
def unassigned_ticket(db, customer_user):
    """Ticket not yet assigned — agent cannot request a suggest for this."""
    return Ticket.objects.create(
        creator=customer_user,
        title="Leave policy question",
        description="What is the annual leave policy for employees?",
        priority="low",
        category="general",
    )


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 — AUTH VALIDATION
# ─────────────────────────────────────────────────────────────────────────────

class TestAuth:
    """Login → token → /api/me/ must return 200 with correct user data."""

    def test_login_returns_tokens(self, db):
        """Valid credentials → 200 with access + refresh tokens."""
        User.objects.create_user(username="auth_user", password="Pass@123!", role="customer")
        c = APIClient()
        resp = c.post("/api/login/", {"username": "auth_user", "password": "Pass@123!"})
        assert resp.status_code == 200, f"Login failed: {resp.data}"
        assert "access" in resp.data, "No access token in response"
        assert "refresh" in resp.data, "No refresh token in response"
        assert "user" in resp.data, "No user object in response"
        print("\n[PASS] Login returns access + refresh tokens")

    def test_login_wrong_password_returns_401(self, db):
        """Wrong password → 401 (never leaks token)."""
        User.objects.create_user(username="auth_user2", password="Pass@123!", role="customer")
        c = APIClient()
        resp = c.post("/api/login/", {"username": "auth_user2", "password": "WRONG"})
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}"
        print("[PASS] Wrong password → 401")

    def test_me_with_valid_token_returns_200(self, agent_user):
        """Valid Bearer token → /api/me/ returns 200 + user data."""
        c = _auth_client(agent_user)
        resp = c.get("/api/me/")
        assert resp.status_code == 200, f"/api/me/ failed: {resp.data}"
        # UserSerializer exposes 'email' and 'role', not 'username'
        assert resp.data["email"] == agent_user.email
        assert resp.data["role"] == "agent"
        print("[PASS] /api/me/ returns 200 with correct user data")

    def test_me_without_token_returns_401(self, db):
        """No token → /api/me/ must return 401."""
        resp = APIClient().get("/api/me/")
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}"
        print("[PASS] /api/me/ without token → 401")

    def test_token_refresh_works(self, agent_user):
        """POST /api/token/refresh/ with valid refresh → new access token."""
        refresh = str(RefreshToken.for_user(agent_user))
        c = APIClient()
        resp = c.post("/api/token/refresh/", {"refresh": refresh})
        assert resp.status_code == 200, f"Token refresh failed: {resp.data}"
        assert "access" in resp.data, "No new access token returned"
        print("[PASS] Token refresh returns new access token")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 — KB SEARCH  (unit — uses real FAISS index on disk)
# ─────────────────────────────────────────────────────────────────────────────

class TestKBSearch:
    """Direct rag_service.search_knowledge_base() — no HTTP, tests the core logic."""

    def test_search_employee_returns_results(self):
        """'employee' query → ≥1 result in < 2 s."""
        from rag_service import search_knowledge_base, is_model_ready

        # Model must be loaded (pre-warmed in apps.py; load here if not ready)
        if not is_model_ready():
            from rag_service import get_model
            get_model()

        t0 = time.monotonic()
        results = search_knowledge_base("employee", top_k=3)
        elapsed = time.monotonic() - t0

        assert len(results) > 0, "KB search for 'employee' returned 0 results — FAISS index empty?"
        assert elapsed < 2.0, f"KB search took {elapsed:.2f}s — exceeds 2 s limit"
        top = results[0]
        assert "chunk" in top and len(top["chunk"]) > 10, "Result chunk is empty"
        assert "score" in top, "Result missing 'score' field"
        print(f"\n[PASS] KB search 'employee' → {len(results)} result(s) in {elapsed:.3f}s")
        print(f"       Top result: score={top['score']:.3f} title={top.get('title','')} chunk[:80]={top['chunk'][:80]}")

    def test_search_leave_policy_returns_chunks(self):
        """'leave policy' query → chunk_count > 0 with meaningful content."""
        from rag_service import search_knowledge_base, get_model, is_model_ready

        if not is_model_ready():
            get_model()

        results = search_knowledge_base("leave policy", top_k=3)
        assert len(results) > 0, "KB search for 'leave policy' returned 0 chunks"
        for r in results:
            assert len(r.get("chunk", "")) >= 10, f"Chunk too short: {r.get('chunk','')[:50]}"
        print(f"[PASS] KB search 'leave policy' → {len(results)} chunk(s)")

    def test_search_returns_score_between_0_and_1(self):
        """Scores must be in (0, 1] — sanity check on score normalisation."""
        from rag_service import search_knowledge_base, get_model, is_model_ready

        if not is_model_ready():
            get_model()

        results = search_knowledge_base("office policy", top_k=3)
        for r in results:
            s = r["score"]
            assert 0 < s <= 1.0, f"Score {s} outside (0,1]"
        print(f"[PASS] All scores in (0,1]")

    def test_empty_index_guard_returns_empty_list(self):
        """search_knowledge_base returns [] when get_index() returns (None, [])."""
        from rag_service import search_knowledge_base
        # Mock get_index() at the rag_service level so it returns (None, [])
        # regardless of disk state — simulates FAISS being unavailable.
        with patch("rag_service.get_index", return_value=(None, [])):
            results = search_knowledge_base("anything")
        assert results == [], f"Expected [] when index is None, got {results}"
        print("[PASS] None index guard → returns []")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 — RAG RETRIEVAL via API  (agent-authenticated)
# ─────────────────────────────────────────────────────────────────────────────

class TestRAGRetrieval:
    """POST /api/ai/search/ — tests the HTTP layer of RAG retrieval."""

    def test_search_endpoint_returns_results(self, agent_user):
        """/api/ai/search/ with 'employee' → results list non-empty."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        c = _auth_client(agent_user)
        resp = c.post("/api/ai/search/", {"query": "employee"})
        assert resp.status_code == 200, f"/api/ai/search/ returned {resp.status_code}: {resp.data}"
        results = resp.data.get("results", [])
        assert len(results) > 0, "RAG search returned 0 results via API"
        print(f"\n[PASS] /api/ai/search/ 'employee' → {len(results)} result(s)")

    def test_search_endpoint_requires_auth(self, db):
        """Unauthenticated request to /api/ai/search/ → 401."""
        resp = APIClient().post("/api/ai/search/", {"query": "test"})
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}"
        print("[PASS] /api/ai/search/ without token → 401")

    def test_search_endpoint_requires_agent_role(self, customer_user):
        """Customer role → /api/ai/search/ must return 403."""
        c = _auth_client(customer_user)
        resp = c.post("/api/ai/search/", {"query": "test"})
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        print("[PASS] /api/ai/search/ customer role → 403")

    def test_search_empty_query_returns_400(self, agent_user):
        """Empty query → 400 not 500."""
        c = _auth_client(agent_user)
        resp = c.post("/api/ai/search/", {"query": ""})
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
        print("[PASS] /api/ai/search/ empty query → 400")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 — AI SUGGESTION  (mocked Groq + real RAG retrieval)
# ─────────────────────────────────────────────────────────────────────────────

class TestAISuggestion:
    """POST /api/ai/suggest/ — tests the full suggest pipeline."""

    def test_suggest_returns_non_empty_suggestion(self, agent_user, assigned_ticket):
        """AI suggest for overheating ticket → non-empty suggestion string."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        mock_reply = (
            "Thank you for reporting the overheating issue. "
            "Please try cleaning the laptop vents and ensure the cooling fan is functioning. "
            "You may also check for resource-intensive background processes."
        )

        with patch("groq_client.get_client") as mock_gc:
            mock_client = MagicMock()
            mock_gc.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = mock_reply
            mock_client.chat.completions.create.return_value = mock_resp

            c = _auth_client(agent_user)
            resp = c.post("/api/ai/suggest/", {"ticket_id": assigned_ticket.id})

        assert resp.status_code == 200, f"/api/ai/suggest/ returned {resp.status_code}: {resp.data}"
        suggestion = resp.data.get("suggestion", "")
        assert len(suggestion) > 20, f"Suggestion too short or empty: {repr(suggestion)}"
        assert suggestion != "The AI suggestion timed out.", "Got timeout placeholder"
        print(f"\n[PASS] AI suggest → {len(suggestion)} chars")
        print(f"       Preview: {suggestion[:100]}")

    def test_suggest_with_real_groq(self, agent_user, assigned_ticket):
        """End-to-end: real FAISS retrieval + real Groq LLM → non-empty, non-error suggestion."""
        import os
        if not os.environ.get("GROQ_API_KEY"):
            pytest.skip("GROQ_API_KEY not set — skipping live Groq test")

        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        c = _auth_client(agent_user)
        t0 = time.monotonic()
        resp = c.post("/api/ai/suggest/", {"ticket_id": assigned_ticket.id})
        elapsed = time.monotonic() - t0

        assert resp.status_code == 200, f"Live Groq suggest returned {resp.status_code}: {resp.data}"
        suggestion = resp.data.get("suggestion", "")

        # Must be a real suggestion, not an error fallback
        error_fallbacks = [
            "Unable to generate a suggestion",
            "The AI suggestion timed out",
            "AI service not configured",
        ]
        for fallback in error_fallbacks:
            assert fallback not in suggestion, \
                f"Live Groq returned error fallback (model may be decommissioned): {repr(suggestion)}"

        assert len(suggestion) > 40, f"Live Groq suggestion too short: {repr(suggestion)}"
        assert elapsed < 30, f"Live Groq took {elapsed:.1f}s — too slow"
        print(f"\n[PASS] Live Groq suggest → {len(suggestion)} chars in {elapsed:.2f}s")
        print(f"       Preview: {suggestion[:120]}")

    def test_suggest_requires_agent_role(self, customer_user, unassigned_ticket):
        """Customer → /api/ai/suggest/ must return 403."""
        c = _auth_client(customer_user)
        resp = c.post("/api/ai/suggest/", {"ticket_id": unassigned_ticket.id})
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        print("[PASS] /api/ai/suggest/ customer role → 403")

    def test_suggest_missing_ticket_id_returns_400(self, agent_user):
        """Missing ticket_id → 400."""
        c = _auth_client(agent_user)
        resp = c.post("/api/ai/suggest/", {})
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
        print("[PASS] /api/ai/suggest/ missing ticket_id → 400")

    def test_suggest_nonexistent_ticket_returns_404(self, agent_user):
        """ticket_id=99999 → 404."""
        c = _auth_client(agent_user)
        resp = c.post("/api/ai/suggest/", {"ticket_id": 99999})
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}"
        print("[PASS] /api/ai/suggest/ nonexistent ticket → 404")

    def test_suggest_other_agents_ticket_returns_403(self, db, assigned_ticket):
        """Agent requesting suggest for another agent's ticket → 403."""
        other = User.objects.create_user(
            username="pip_other_agent", email="pip_other@test.com",
            password="Test@1234!", role="agent",
        )
        c = _auth_client(other)
        resp = c.post("/api/ai/suggest/", {"ticket_id": assigned_ticket.id})
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        print("[PASS] /api/ai/suggest/ other agent's ticket → 403")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 5 — API HEALTH  (200 responses, correct error codes)
# ─────────────────────────────────────────────────────────────────────────────

class TestAPIHealth:
    """All key endpoints must return the correct HTTP status codes."""

    def test_chat_endpoint_200(self, db):
        """/api/chat/ with valid query → 200 (or 503 if model still loading)."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        mock_reply = "Based on the knowledge base, employees are entitled to 20 days of annual leave."

        with patch("groq_client.get_client") as mock_gc:
            mock_client = MagicMock()
            mock_gc.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = mock_reply
            mock_client.chat.completions.create.return_value = mock_resp

            c = APIClient()
            resp = c.post("/api/chat/", {"query": "What is the leave policy?"})

        assert resp.status_code in (200, 503), f"/api/chat/ returned {resp.status_code}: {resp.data}"
        if resp.status_code == 200:
            assert "answer" in resp.data, "No 'answer' in /api/chat/ response"
        print(f"\n[PASS] /api/chat/ → {resp.status_code}")

    def test_chat_greeting_short_circuit(self, db):
        """/api/chat/ with a greeting bypasses RAG and returns instantly."""
        c = APIClient()
        t0 = time.monotonic()
        resp = c.post("/api/chat/", {"query": "hello"})
        elapsed = time.monotonic() - t0
        assert resp.status_code == 200, f"Greeting returned {resp.status_code}"
        assert elapsed < 1.0, f"Greeting took {elapsed:.2f}s — no short-circuit?"
        print(f"[PASS] Greeting short-circuit → 200 in {elapsed:.3f}s")

    def test_ai_suggest_endpoint_accessible(self, agent_user, assigned_ticket):
        """/api/ai/suggest/ is reachable and returns 200 with mocked Groq."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        with patch("groq_client.get_client") as mock_gc:
            mock_client = MagicMock()
            mock_gc.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = "Please restart the cooling system."
            mock_client.chat.completions.create.return_value = mock_resp

            c = _auth_client(agent_user)
            resp = c.post("/api/ai/suggest/", {"ticket_id": assigned_ticket.id})

        assert resp.status_code == 200, f"/api/ai/suggest/ health check failed: {resp.status_code}: {resp.data}"
        print(f"[PASS] /api/ai/suggest/ → 200")

    def test_ai_search_endpoint_accessible(self, agent_user):
        """/api/ai/search/ is reachable by agent and returns 200."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        c = _auth_client(agent_user)
        resp = c.post("/api/ai/search/", {"query": "employee leave"})
        assert resp.status_code == 200, f"/api/ai/search/ health check failed: {resp.status_code}"
        print(f"[PASS] /api/ai/search/ → 200")

    def test_kb_list_accessible_to_agent(self, agent_user):
        """/api/kb/ list is reachable by agent and returns 200."""
        c = _auth_client(agent_user)
        resp = c.get("/api/kb/")
        assert resp.status_code == 200, f"/api/kb/ returned {resp.status_code}"
        print(f"[PASS] /api/kb/ → 200 ({len(resp.data)} docs)")

    def test_kb_stats_accessible_to_agent(self, agent_user):
        """/api/kb/stats/ returns 200 with vector counts."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        c = _auth_client(agent_user)
        resp = c.get("/api/kb/stats/")
        assert resp.status_code == 200, f"/api/kb/stats/ returned {resp.status_code}"
        assert "total_vectors" in resp.data, "Missing 'total_vectors' in stats"
        print(f"[PASS] /api/kb/stats/ → 200 (vectors={resp.data.get('total_vectors')})")

    def test_no_endpoint_returns_500(self, agent_user, assigned_ticket, db):
        """None of the core endpoints should return 500."""
        from rag_service import get_model, is_model_ready
        if not is_model_ready():
            get_model()

        with patch("groq_client.get_client") as mock_gc:
            mock_client = MagicMock()
            mock_gc.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = "Test response"
            mock_client.chat.completions.create.return_value = mock_resp

            c = _auth_client(agent_user)
            endpoints = [
                ("GET",  "/api/me/",          None),
                ("GET",  "/api/kb/",           None),
                ("GET",  "/api/kb/stats/",     None),
                ("POST", "/api/ai/search/",    {"query": "test"}),
                ("POST", "/api/ai/suggest/",   {"ticket_id": assigned_ticket.id}),
            ]
            failures = []
            for method, url, data in endpoints:
                if method == "GET":
                    r = c.get(url)
                else:
                    r = c.post(url, data)
                if r.status_code == 500:
                    failures.append(f"{method} {url} → 500")

        assert not failures, "500 errors found:\n" + "\n".join(failures)
        print("[PASS] No 500 errors on any core endpoint")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 6 — GROQ CLIENT UNIT TESTS  (mocked)
# ─────────────────────────────────────────────────────────────────────────────

class TestGroqClient:
    """Validate groq_client.py behaviour with mocked Groq responses."""

    def test_generate_rag_response_returns_string(self):
        """generate_rag_response with mocked Groq → returns non-empty string."""
        from groq_client import generate_rag_response

        mock_text = "The annual leave policy grants 20 days per year."
        with patch("groq_client.get_client") as mock_gc:
            mock_client = Mock()  # Mock (not MagicMock) — no magic methods needed on the client
            mock_gc.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = mock_text
            mock_client.chat.completions.create.return_value = mock_resp

            result = generate_rag_response("What is the leave policy?", "Context: 20 days annual leave.")

        assert result == mock_text, f"Unexpected result: {result}"
        print(f"[PASS] generate_rag_response → {len(result)} chars")

    def test_generate_suggested_reply_returns_string(self):
        """generate_suggested_reply with mocked Groq → returns non-empty string."""
        from groq_client import generate_suggested_reply

        mock_text = "Please ensure adequate ventilation around the device."
        with patch("groq_client.get_client") as mock_gc:
            mock_client = MagicMock()
            mock_gc.return_value = mock_client
            mock_resp = MagicMock()
            mock_resp.choices[0].message.content = mock_text
            mock_client.chat.completions.create.return_value = mock_resp

            result = generate_suggested_reply(
                "Laptop overheating",
                "Laptop gets very hot after 15 min",
                "Context: clean vents, monitor CPU usage",
                [{"sender_role": "customer", "message": "My laptop is overheating"}],
            )

        assert result == mock_text, f"Unexpected result: {result}"
        print(f"[PASS] generate_suggested_reply → {len(result)} chars")

    def test_correct_models_used(self):
        """Confirm groq_client uses llama-3.1-8b-instant (not decommissioned models)."""
        import groq_client
        import inspect
        source = inspect.getsource(groq_client)

        # llama-3.3-70b-versatile must NOT appear (causes 28s+ timeouts)
        assert "llama-3.3-70b-versatile" not in source, \
            "llama-3.3-70b-versatile still present — causes pipeline timeouts"

        # llama3-8b-8192 is DECOMMISSIONED by Groq — must not be used anywhere
        assert "llama3-8b-8192" not in source, \
            "llama3-8b-8192 is decommissioned by Groq — remove it immediately"

        # All three LLM functions should use llama-3.1-8b-instant
        assert source.count('model="llama-3.1-8b-instant"') == 3, \
            f"Expected 3 uses of llama-3.1-8b-instant, found {source.count('model=\"llama-3.1-8b-instant\"')}"

        print("[PASS] Model IDs correct — all 3 functions use llama-3.1-8b-instant")

    def test_groq_timeout_is_safe(self):
        """GROQ_TIMEOUT (20s) must be well under the 35s axios client timeout."""
        import groq_client

        # Pipeline is now synchronous — Groq's own timeout is the only cap.
        # It must be < 35s so Django always responds before axios kills the connection.
        assert groq_client.GROQ_TIMEOUT < 35, \
            f"GROQ_TIMEOUT={groq_client.GROQ_TIMEOUT} must be < 35s (axios frontend timeout)"
        assert groq_client.GROQ_TIMEOUT > 0, \
            "GROQ_TIMEOUT must be > 0"
        print(f"[PASS] GROQ_TIMEOUT={groq_client.GROQ_TIMEOUT}s — safe (< 35s axios timeout)")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 — KB DOCUMENT STATUS
# ─────────────────────────────────────────────────────────────────────────────

class TestKBDocumentStatus:
    """Verify KB documents in the database have consistent status."""

    def test_all_kb_docs_are_ready_or_error(self, db):
        """No KB document should be stuck in 'processing' state."""
        from api.models import KBDocument
        stuck = KBDocument.objects.filter(status="processing")
        if stuck.exists():
            names = list(stuck.values_list("original_filename", flat=True))
            pytest.fail(
                f"KB documents stuck in 'processing' state: {names}\n"
                "Fix: re-upload the file or run the rebuild endpoint."
            )
        print("[PASS] No documents stuck in 'processing' state")

    def test_ready_docs_have_chunks(self, db):
        """All 'ready' KB documents must have chunk_count > 0."""
        from api.models import KBDocument
        bad = KBDocument.objects.filter(status="ready", chunk_count=0)
        if bad.exists():
            names = list(bad.values_list("original_filename", flat=True))
            pytest.fail(f"'ready' documents with 0 chunks: {names}")
        print("[PASS] All ready documents have chunk_count > 0")
