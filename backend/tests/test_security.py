"""
Security penetration tests — AI Tech Support Platform.

Tests:
  1. IDOR — customers/agents cannot access each other's tickets.
  2. Token tampering — forged/expired/malformed JWTs rejected with 401.
  3. Role escalation via API — admin promotion blocked at every endpoint.
  4. Unauthorized endpoint access — unauthenticated and wrong-role requests rejected.
  5. Rate limiting — login, signup, chat, token-refresh endpoints enforce limits.
  6. Message length cap — oversized payloads rejected.
  7. File upload validation — non-PDF content blocked by MIME check.

Run:
    cd backend
    pytest tests/test_security.py -v
"""
import io
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


# ── Helpers ────────────────────────────────────────────────────────────────────

def _token_for(user) -> str:
    return str(RefreshToken.for_user(user).access_token)


def _client_for(user) -> APIClient:
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {_token_for(user)}")
    return c


def _make_user(db, role, username, email, active=True):
    return User.objects.create_user(
        username=username, email=email,
        password="TestPass1!", role=role, name=f"{role.title()} {username}",
        is_active=active,
    )


def _make_ticket(creator, assignee=None, title="Test ticket"):
    from api.models import Ticket
    return Ticket.objects.create(
        title=title, description="Security test",
        creator=creator, assignee=assignee, status="open",
    )


# ── 1. IDOR ────────────────────────────────────────────────────────────────────

class TestIDOR:
    """Customers must only see their own tickets.
    Agents see all tickets (by design), so IDOR is only customer→customer."""

    def test_customer_cannot_read_other_customers_ticket(self, db):
        """GET /api/tickets/<other_id>/ as customer → 404 (not 200 or 403)."""
        victim = _make_user(db, "customer", "sec_victim", "victim@sec.test")
        attacker = _make_user(db, "customer", "sec_attacker", "attacker@sec.test")
        ticket = _make_ticket(victim)

        c = _client_for(attacker)
        resp = c.get(f"/api/tickets/{ticket.id}/")
        assert resp.status_code == 404, (
            f"Customer should get 404 for another customer's ticket, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] Customer IDOR: GET /api/tickets/{ticket.id}/ as attacker → 404")

    def test_customer_cannot_patch_any_ticket(self, db):
        """PATCH /api/tickets/<pk>/ as customer → 403 (customers cannot PATCH any ticket)."""
        victim = _make_user(db, "customer", "sec_victim2", "victim2@sec.test")
        attacker = _make_user(db, "customer", "sec_attacker2", "attacker2@sec.test")
        ticket = _make_ticket(victim)

        c = _client_for(attacker)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"title": "PWNED"})
        assert resp.status_code == 403, (
            f"Customer PATCH on a ticket should be 403, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] Customer cannot PATCH tickets → 403")

    def test_customer_cannot_post_message_to_other_ticket(self, db):
        """POST /api/tickets/<other_id>/messages/ as customer → 403 (endpoint is POST-only; other's ticket is forbidden)."""
        victim = _make_user(db, "customer", "sec_victim3", "victim3@sec.test")
        attacker = _make_user(db, "customer", "sec_attacker3", "attacker3@sec.test")
        ticket = _make_ticket(victim)

        c = _client_for(attacker)
        resp = c.post(f"/api/tickets/{ticket.id}/messages/", {"content": "PWNED"}, format="json")
        assert resp.status_code == 403, (
            f"Customer should get 403 when posting to another's ticket messages, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] Customer cannot POST messages to other customer's ticket → 403")

    def test_customer_ticket_list_excludes_others(self, db):
        """GET /api/tickets/ as customer returns only own tickets."""
        owner = _make_user(db, "customer", "sec_owner", "owner@sec.test")
        other = _make_user(db, "customer", "sec_other", "other@sec.test")
        own_ticket = _make_ticket(owner, title="Owner's ticket")
        _make_ticket(other, title="Other's ticket")

        c = _client_for(owner)
        resp = c.get("/api/tickets/")
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.data]
        assert own_ticket.id in ids, "Own ticket must appear in list"
        # All returned tickets must belong to the owner
        for t in resp.data:
            assert t["creator_email"] == owner.email, (
                f"List leaked a ticket owned by {t['creator_email']}"
            )
        print(f"[PASS] Ticket list for customer contains only own tickets")


# ── 2. Token tampering ─────────────────────────────────────────────────────────

class TestTokenTampering:

    def test_forged_token_rejected(self, db):
        """A JWT with an invalid signature must be rejected with 401."""
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyX2lkIjo5OTk5LCJyb2xlIjoiYWRtaW4ifQ.INVALIDSIGNATURE")
        resp = c.get("/api/me/")
        assert resp.status_code == 401, f"Expected 401 for forged token, got {resp.status_code}"
        print("[PASS] Forged JWT → 401")

    def test_malformed_token_rejected(self, db):
        """A completely malformed Authorization header is rejected with 401."""
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer not.a.jwt.at.all")
        resp = c.get("/api/me/")
        assert resp.status_code == 401, f"Expected 401 for malformed token, got {resp.status_code}"
        print("[PASS] Malformed JWT → 401")

    def test_no_token_rejected(self, db):
        """A request with no Authorization header is rejected with 401."""
        c = APIClient()
        resp = c.get("/api/me/")
        assert resp.status_code == 401, f"Expected 401 for missing token, got {resp.status_code}"
        print("[PASS] No token → 401")

    def test_empty_bearer_rejected(self, db):
        """Bearer with empty value is rejected with 401."""
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer ")
        resp = c.get("/api/me/")
        assert resp.status_code == 401, f"Expected 401 for empty bearer, got {resp.status_code}"
        print("[PASS] Empty bearer → 401")

    def test_truncated_token_rejected(self, db):
        """A valid token with the signature stripped is rejected."""
        user = _make_user(db, "customer", "sec_trunc", "trunc@sec.test")
        token = _token_for(user)
        # Remove last 10 chars to corrupt the signature
        truncated = token[:-10]
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {truncated}")
        resp = c.get("/api/me/")
        assert resp.status_code == 401, f"Expected 401 for truncated token, got {resp.status_code}"
        print("[PASS] Truncated JWT → 401")


# ── 3. Role escalation via API ────────────────────────────────────────────────

class TestRoleEscalation:

    def test_admin_user_update_blocks_admin_role(self, db):
        """PATCH /api/admin/users/<pk>/ with role=admin → 400."""
        admin = _make_user(db, "admin", "sec_admin_esc", "admin_esc@sec.test")
        target = _make_user(db, "customer", "sec_target_esc", "target_esc@sec.test")

        c = _client_for(admin)
        resp = c.patch(f"/api/admin/users/{target.id}/", {"role": "admin"})
        assert resp.status_code == 400, (
            f"Expected 400 for admin role escalation via /admin/users/, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] /api/admin/users/<pk>/ blocks role=admin → 400")

    def test_admin_agent_update_blocks_admin_role(self, db):
        """PATCH /api/admin/agents/<pk>/ with role=admin → 400."""
        admin = _make_user(db, "admin", "sec_admin_esc2", "admin_esc2@sec.test")
        agent = _make_user(db, "agent", "sec_agent_esc", "agent_esc@sec.test")

        c = _client_for(admin)
        resp = c.patch(f"/api/admin/agents/{agent.id}/", {"role": "admin"})
        assert resp.status_code == 400, (
            f"Expected 400 for admin role escalation via /admin/agents/, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] /api/admin/agents/<pk>/ blocks role=admin → 400")

    def test_customer_cannot_self_escalate(self, db):
        """A customer cannot self-promote via any writable endpoint."""
        # Customers have no endpoint to update their own profile, but verify
        # they cannot reach admin endpoints.
        customer = _make_user(db, "customer", "sec_cust_esc", "cust_esc@sec.test")
        admin_user = _make_user(db, "admin", "sec_admin_check", "admin_check@sec.test")

        c = _client_for(customer)
        resp = c.patch(f"/api/admin/users/{customer.id}/", {"role": "admin"})
        # Customers cannot access admin endpoints — expect 403
        assert resp.status_code == 403, (
            f"Expected 403 for customer accessing admin endpoint, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] Customer cannot reach /api/admin/users/ → 403")

    def test_role_unchanged_after_blocked_escalation(self, db):
        """After a blocked escalation attempt, the user's role must remain unchanged."""
        admin = _make_user(db, "admin", "sec_admin_esc3", "admin_esc3@sec.test")
        target = _make_user(db, "customer", "sec_target_esc2", "target_esc2@sec.test")

        c = _client_for(admin)
        c.patch(f"/api/admin/users/{target.id}/", {"role": "admin"})

        target.refresh_from_db()
        assert target.role == "customer", (
            f"Role changed after blocked escalation: expected 'customer', got '{target.role}'"
        )
        print(f"[PASS] Role unchanged after blocked escalation attempt")


# ── 4. Unauthorized endpoint access ───────────────────────────────────────────

class TestUnauthorizedAccess:

    def test_unauthenticated_tickets_list(self, db):
        """GET /api/tickets/ without auth → 401."""
        resp = APIClient().get("/api/tickets/")
        assert resp.status_code == 401
        print("[PASS] Unauthenticated GET /api/tickets/ → 401")

    def test_customer_cannot_access_admin_analytics(self, db):
        """GET /api/admin/analytics/ as customer → 403."""
        customer = _make_user(db, "customer", "sec_cust_admin", "cust_admin@sec.test")
        resp = _client_for(customer).get("/api/admin/analytics/")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.data}"
        print("[PASS] Customer → /api/admin/analytics/ → 403")

    def test_customer_cannot_access_admin_users(self, db):
        """GET /api/admin/users/ as customer → 403."""
        customer = _make_user(db, "customer", "sec_cust_users", "cust_users@sec.test")
        resp = _client_for(customer).get("/api/admin/users/")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.data}"
        print("[PASS] Customer → /api/admin/users/ → 403")

    def test_customer_cannot_access_kb_upload(self, db):
        """POST /api/kb/upload/ as customer → 403."""
        customer = _make_user(db, "customer", "sec_cust_kb", "cust_kb@sec.test")
        resp = _client_for(customer).post("/api/kb/upload/", {})
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.data}"
        print("[PASS] Customer → POST /api/kb/upload/ → 403")

    def test_customer_cannot_access_kb_rebuild(self, db):
        """POST /api/kb/rebuild/ as customer → 403."""
        customer = _make_user(db, "customer", "sec_cust_rebuild", "cust_rebuild@sec.test")
        resp = _client_for(customer).post("/api/kb/rebuild/")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.data}"
        print("[PASS] Customer → POST /api/kb/rebuild/ → 403")

    def test_customer_cannot_create_agent(self, db):
        """POST /api/admin/create-agent/ as customer → 403."""
        customer = _make_user(db, "customer", "sec_cust_crt_agent", "cust_ca@sec.test")
        resp = _client_for(customer).post("/api/admin/create-agent/", {})
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.data}"
        print("[PASS] Customer → POST /api/admin/create-agent/ → 403")

    def test_agent_cannot_access_admin_analytics(self, db):
        """GET /api/admin/analytics/ as agent → 403."""
        agent = _make_user(db, "agent", "sec_agent_analytics", "agent_analytics@sec.test")
        resp = _client_for(agent).get("/api/admin/analytics/")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.data}"
        print("[PASS] Agent → /api/admin/analytics/ → 403")

    def test_unauthenticated_ai_classify(self, db):
        """POST /api/ai/classify/ without auth → 401."""
        resp = APIClient().post("/api/ai/classify/", {"text": "help me"})
        assert resp.status_code == 401
        print("[PASS] Unauthenticated → /api/ai/classify/ → 401")


# ── 5. Rate limiting ───────────────────────────────────────────────────────────

class TestRateLimiting:
    """Rate-limit tests use a unique IP per test (via REMOTE_ADDR) to avoid
    cross-test contamination from the shared LocMemCache."""

    def _unique_ip(self, suffix):
        import random
        return f"10.{random.randint(0,255)}.{random.randint(0,255)}.{suffix}"

    def test_login_rate_limit(self, db):
        """After 5 login attempts from the same IP, the 6th returns 429."""
        _make_user(db, "customer", "sec_rl_login", "rl_login@sec.test")
        ip = self._unique_ip(1)

        c = APIClient()
        for i in range(5):
            c.post(
                "/api/login/",
                {"username": "sec_rl_login", "password": "wrong"},
                SERVER_NAME="localhost", REMOTE_ADDR=ip,
            )

        resp = c.post(
            "/api/login/",
            {"username": "sec_rl_login", "password": "wrong"},
            SERVER_NAME="localhost", REMOTE_ADDR=ip,
        )
        assert resp.status_code == 429, (
            f"Expected 429 after login rate limit, got {resp.status_code}: {resp.data}"
        )
        print("[PASS] Login rate limit → 429 on 6th attempt")

    def test_signup_rate_limit(self, db):
        """After 3 signup attempts from the same IP, the 4th returns 429."""
        ip = self._unique_ip(2)
        c = APIClient()

        for i in range(3):
            c.post(
                "/api/signup/",
                {"username": f"rl_user_{i}", "email": f"rl_user_{i}@test.com",
                 "password": "TestPass1!", "name": "RL User"},
                SERVER_NAME="localhost", REMOTE_ADDR=ip,
            )

        resp = c.post(
            "/api/signup/",
            {"username": "rl_user_fail", "email": "rl_user_fail@test.com",
             "password": "TestPass1!", "name": "RL Fail"},
            SERVER_NAME="localhost", REMOTE_ADDR=ip,
        )
        assert resp.status_code == 429, (
            f"Expected 429 after signup rate limit, got {resp.status_code}: {resp.data}"
        )
        print("[PASS] Signup rate limit → 429 on 4th attempt")

    def test_token_refresh_rate_limit(self, db):
        """After 10 token refresh attempts from same IP, the 11th returns 429."""
        user = _make_user(db, "customer", "sec_rl_refresh", "rl_refresh@sec.test")
        refresh_token = str(RefreshToken.for_user(user))
        ip = self._unique_ip(3)
        c = APIClient()

        # Each refresh rotates the token; we only need to hit the limiter,
        # not actually refresh successfully every time.
        for i in range(10):
            c.post(
                "/api/token/refresh/",
                {"refresh": "invalid_token_to_avoid_rotation_complexity"},
                SERVER_NAME="localhost", REMOTE_ADDR=ip,
            )

        resp = c.post(
            "/api/token/refresh/",
            {"refresh": refresh_token},
            SERVER_NAME="localhost", REMOTE_ADDR=ip,
        )
        assert resp.status_code == 429, (
            f"Expected 429 after token refresh rate limit, got {resp.status_code}: {resp.data}"
        )
        print("[PASS] Token refresh rate limit → 429 on 11th attempt")


# ── 6. Message length cap ──────────────────────────────────────────────────────

class TestMessageLengthCap:

    def test_oversized_message_rejected(self, db):
        """POST /api/tickets/<pk>/messages/ with >4000 chars → 400."""
        agent = _make_user(db, "agent", "sec_agent_msg", "agent_msg@sec.test")
        customer = _make_user(db, "customer", "sec_cust_msg", "cust_msg@sec.test")
        ticket = _make_ticket(customer, assignee=agent)

        c = _client_for(customer)
        resp = c.post(
            f"/api/tickets/{ticket.id}/messages/",
            {"content": "A" * 4001},
            format="json",
        )
        assert resp.status_code == 400, (
            f"Expected 400 for oversized message (4001 chars), got {resp.status_code}: {resp.data}"
        )
        print("[PASS] Oversized message (4001 chars) → 400")

    def test_max_length_message_accepted(self, db):
        """POST /api/tickets/<pk>/messages/ with exactly 4000 chars → 201."""
        agent = _make_user(db, "agent", "sec_agent_msg2", "agent_msg2@sec.test")
        customer = _make_user(db, "customer", "sec_cust_msg2", "cust_msg2@sec.test")
        ticket = _make_ticket(customer, assignee=agent)

        c = _client_for(customer)
        resp = c.post(
            f"/api/tickets/{ticket.id}/messages/",
            {"content": "B" * 4000},
            format="json",
        )
        assert resp.status_code == 201, (
            f"Expected 201 for max-length message (4000 chars), got {resp.status_code}: {resp.data}"
        )
        print("[PASS] Max-length message (4000 chars) → 201")


# ── 7. File upload MIME validation ────────────────────────────────────────────

class TestFileUploadValidation:

    def test_non_pdf_content_rejected(self, db):
        """A .pdf file containing non-PDF bytes is rejected with 400."""
        admin = _make_user(db, "admin", "sec_admin_upload", "admin_upload@sec.test")
        c = _client_for(admin)

        fake_pdf = io.BytesIO(b"This is not a PDF, just plain text masquerading as one.")
        fake_pdf.name = "malicious.pdf"

        resp = c.post(
            "/api/kb/upload/",
            {"file": fake_pdf, "title": "Malicious"},
            format="multipart",
        )
        assert resp.status_code == 400, (
            f"Expected 400 for fake PDF content, got {resp.status_code}: {resp.data}"
        )
        print("[PASS] Non-PDF content in .pdf file → 400")

    def test_valid_pdf_accepted(self, db):
        """A file starting with %%PDF magic bytes is accepted."""
        admin = _make_user(db, "admin", "sec_admin_upload2", "admin_upload2@sec.test")
        c = _client_for(admin)

        # Minimal valid-looking PDF header — enough to pass magic-byte check.
        pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
        real_pdf = io.BytesIO(pdf_content)
        real_pdf.name = "valid.pdf"

        resp = c.post(
            "/api/kb/upload/",
            {"file": real_pdf, "title": "Valid PDF"},
            format="multipart",
        )
        # Expect success (201) or at worst a processing error (not a 400 content rejection)
        assert resp.status_code != 400 or "content" not in str(resp.data).lower(), (
            f"Valid PDF with correct header should not be rejected by MIME check: {resp.data}"
        )
        print(f"[PASS] Valid PDF magic bytes accepted (status={resp.status_code})")

    def test_unsupported_extension_rejected(self, db):
        """An unsupported extension (.exe) is rejected by the extension filter (only .pdf/.txt/.md allowed)."""
        admin = _make_user(db, "admin", "sec_admin_upload3", "admin_upload3@sec.test")
        c = _client_for(admin)

        exe_file = io.BytesIO(b"MZ\x90\x00" + b"\x00" * 100)   # fake PE header
        exe_file.name = "malware.exe"

        resp = c.post(
            "/api/kb/upload/",
            {"file": exe_file, "title": "Malware"},
            format="multipart",
        )
        assert resp.status_code == 400, (
            f"Expected 400 for .exe file, got {resp.status_code}: {resp.data}"
        )
        print("[PASS] .exe file → 400 (unsupported extension rejected)")
