"""
Business-rule enforcement tests — AI Tech Support Platform.

RULE 1: Tickets assigned ONLY to active agents.
RULE 2: Ticket status follows strict forward-only lifecycle (no reversals).

Run:
    cd backend
    pytest tests/test_enforcement.py -v
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture
def admin_client(db):
    from rest_framework_simplejwt.tokens import RefreshToken
    admin = User.objects.create_user(
        username="enf_admin", email="enf_admin@test.com",
        password="Admin1!", role="admin", name="Enf Admin",
    )
    # Generate token directly — avoids hitting the login rate limiter in tests.
    token = str(RefreshToken.for_user(admin).access_token)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return c, admin


@pytest.fixture
def active_agent(db):
    return User.objects.create_user(
        username="enf_active_agent", email="enf_active@test.com",
        password="pass", role="agent", name="Active Agent", is_active=True,
    )


@pytest.fixture
def inactive_agent(db):
    return User.objects.create_user(
        username="enf_inactive_agent", email="enf_inactive@test.com",
        password="pass", role="agent", name="Inactive Agent", is_active=False,
    )


@pytest.fixture
def customer_with_ticket(db, active_agent):
    from api.models import Ticket
    customer = User.objects.create_user(
        username="enf_cust", email="enf_cust@test.com",
        password="pass", role="customer", name="Enf Customer",
    )
    ticket = Ticket.objects.create(
        title="Test ticket",
        description="Test description",
        creator=customer,
        assignee=active_agent,
        status="open",
    )
    return customer, ticket


# ── RULE 1 — Active-agent-only assignment ──────────────────────────────────────

class TestAssignmentActiveAgentOnly:

    def test_agent_list_excludes_inactive(self, db, admin_client, active_agent, inactive_agent):
        """GET /api/agents/ must NOT return inactive agents."""
        c, _ = admin_client
        resp = c.get("/api/agents/")
        assert resp.status_code == 200
        emails = [a["email"] for a in resp.data]
        assert active_agent.email in emails, "Active agent must be in list"
        assert inactive_agent.email not in emails, "Inactive agent must NOT be in list"
        print(f"[PASS] GET /api/agents/ excludes inactive agents ({inactive_agent.email} absent)")

    def test_assign_to_active_agent_succeeds(self, db, admin_client, customer_with_ticket, active_agent):
        """PATCH ticket with active agent ID → 200."""
        c, _ = admin_client
        _, ticket = customer_with_ticket
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"assignee_id": active_agent.id})
        assert resp.status_code == 200
        assert resp.data["assignee_id"] == active_agent.id
        print(f"[PASS] Assigning to active agent → 200")

    def test_assign_to_inactive_agent_rejected(self, db, admin_client, customer_with_ticket, inactive_agent):
        """PATCH ticket with inactive agent ID → 400 (queryset excludes inactive)."""
        c, _ = admin_client
        _, ticket = customer_with_ticket
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"assignee_id": inactive_agent.id})
        assert resp.status_code == 400, (
            f"Expected 400 when assigning to inactive agent, got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] Assigning to inactive agent → 400 rejected")

    def test_auto_assign_skips_inactive(self, db):
        """_auto_assign_agent() must never return an inactive agent."""
        from api.views import _auto_assign_agent
        # Create only an inactive agent
        inactive = User.objects.create_user(
            username="aa_inactive", email="aa_inactive@test.com",
            password="pass", role="agent", is_active=False,
        )
        result = _auto_assign_agent()
        if result:
            assert result.is_active, "Auto-assign returned an INACTIVE agent — FAIL"
        assert result is None or result.id != inactive.id
        print(f"[PASS] _auto_assign_agent() skips inactive agents (result={result})")

    def test_auto_assign_picks_active(self, db):
        """_auto_assign_agent() returns an active agent when one exists."""
        from api.views import _auto_assign_agent
        active = User.objects.create_user(
            username="aa_active", email="aa_active@test.com",
            password="pass", role="agent", is_active=True,
        )
        result = _auto_assign_agent()
        assert result is not None
        assert result.is_active
        print(f"[PASS] _auto_assign_agent() → active agent {result.email}")


# ── RULE 2 — Forward-only status lifecycle ────────────────────────────────────

class TestStatusStateMachine:

    def _make_ticket(self, status, active_agent):
        from api.models import Ticket
        customer = User.objects.create_user(
            username=f"sm_cust_{status}", email=f"sm_cust_{status}@test.com",
            password="pass", role="customer",
        )
        return Ticket.objects.create(
            title="SM test", description="desc",
            creator=customer, assignee=active_agent, status=status,
        )

    # ── Valid forward transitions ─────────────────────────────────────────────

    def test_open_to_in_progress(self, db, admin_client, active_agent):
        c, _ = admin_client
        ticket = self._make_ticket("open", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "in_progress"})
        assert resp.status_code == 200
        assert resp.data["status"] == "in_progress"
        print("[PASS] open → in_progress")

    def test_in_progress_to_waiting(self, db, admin_client, active_agent):
        c, _ = admin_client
        ticket = self._make_ticket("in_progress", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "waiting"})
        assert resp.status_code == 200
        assert resp.data["status"] == "waiting"
        print("[PASS] in_progress → waiting")

    def test_in_progress_to_resolved(self, db, admin_client, active_agent):
        c, _ = admin_client
        ticket = self._make_ticket("in_progress", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "resolved"})
        assert resp.status_code == 200
        assert resp.data["status"] == "resolved"
        print("[PASS] in_progress → resolved (optional fast-path)")

    def test_waiting_to_resolved(self, db, admin_client, active_agent):
        c, _ = admin_client
        ticket = self._make_ticket("waiting", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "resolved"})
        assert resp.status_code == 200
        assert resp.data["status"] == "resolved"
        print("[PASS] waiting → resolved")

    def test_full_forward_chain(self, db, admin_client, active_agent):
        """Full lifecycle: open → in_progress → waiting → resolved."""
        c, _ = admin_client
        ticket = self._make_ticket("open", active_agent)

        for from_s, to_s in [
            ("open", "in_progress"),
            ("in_progress", "waiting"),
            ("waiting", "resolved"),
        ]:
            resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": to_s})
            assert resp.status_code == 200, f"Expected 200 for {from_s}→{to_s}, got {resp.status_code}: {resp.data}"
            assert resp.data["status"] == to_s
        print("[PASS] Full chain: open → in_progress → waiting → resolved")

    # ── Invalid backward transitions — must all be rejected 400 ───────────────

    def test_in_progress_to_open_rejected(self, db, admin_client, active_agent):
        """in_progress → open is a backward transition — must be rejected."""
        c, _ = admin_client
        ticket = self._make_ticket("in_progress", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "open"})
        assert resp.status_code == 400, (
            f"Expected 400 for in_progress→open (backward), got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] in_progress → open → 400 rejected")

    def test_waiting_to_open_rejected(self, db, admin_client, active_agent):
        """waiting → open is a backward transition — must be rejected."""
        c, _ = admin_client
        ticket = self._make_ticket("waiting", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "open"})
        assert resp.status_code == 400, (
            f"Expected 400 for waiting→open (backward), got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] waiting → open → 400 rejected")

    def test_waiting_to_in_progress_rejected(self, db, admin_client, active_agent):
        """waiting → in_progress is a backward transition — must be rejected."""
        c, _ = admin_client
        ticket = self._make_ticket("waiting", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "in_progress"})
        assert resp.status_code == 400, (
            f"Expected 400 for waiting→in_progress (backward), got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] waiting → in_progress → 400 rejected")

    def test_resolved_to_open_rejected(self, db, admin_client, active_agent):
        """resolved → open must be rejected — RESOLVED is terminal."""
        c, _ = admin_client
        ticket = self._make_ticket("resolved", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "open"})
        assert resp.status_code == 400, (
            f"Expected 400 for resolved→open (terminal), got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] resolved → open → 400 rejected (terminal state)")

    def test_resolved_to_in_progress_rejected(self, db, admin_client, active_agent):
        """resolved → in_progress must be rejected — RESOLVED is terminal."""
        c, _ = admin_client
        ticket = self._make_ticket("resolved", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "in_progress"})
        assert resp.status_code == 400, (
            f"Expected 400 for resolved→in_progress (terminal), got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] resolved → in_progress → 400 rejected (terminal state)")

    def test_resolved_to_waiting_rejected(self, db, admin_client, active_agent):
        """resolved → waiting must be rejected — RESOLVED is terminal."""
        c, _ = admin_client
        ticket = self._make_ticket("resolved", active_agent)
        resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": "waiting"})
        assert resp.status_code == 400, (
            f"Expected 400 for resolved→waiting (terminal), got {resp.status_code}: {resp.data}"
        )
        print(f"[PASS] resolved → waiting → 400 rejected (terminal state)")

    def test_resolved_is_immutable(self, db, admin_client, active_agent):
        """Once resolved, any status change attempt must fail."""
        c, _ = admin_client
        ticket = self._make_ticket("resolved", active_agent)
        for bad_target in ["open", "in_progress", "waiting", "closed"]:
            resp = c.patch(f"/api/tickets/{ticket.id}/", {"status": bad_target})
            assert resp.status_code == 400, (
                f"Expected 400 for resolved→{bad_target} (terminal), got {resp.status_code}: {resp.data}"
            )
        print("[PASS] resolved is immutable — all status changes rejected")

    # ── API payload manipulation ──────────────────────────────────────────────

    def test_direct_api_invalid_transition_rejected(self, db, admin_client, active_agent):
        """Direct API PATCH with arbitrary status value → 400."""
        c, _ = admin_client
        ticket = self._make_ticket("resolved", active_agent)
        # Attempt to bypass UI by sending raw PATCH
        resp = c.patch(
            f"/api/tickets/{ticket.id}/",
            {"status": "open"},
            format="json",
        )
        assert resp.status_code == 400
        print("[PASS] Direct API PATCH with invalid transition → 400")

    def test_serializer_unit_open_valid_transition(self, db, active_agent):
        """Unit test: TicketUpdateSerializer rejects backward transition at the serializer level."""
        from api.models import Ticket
        from api.serializers import TicketUpdateSerializer

        customer = User.objects.create_user(
            username="su_cust", email="su_cust@test.com",
            password="pass", role="customer",
        )
        ticket = Ticket.objects.create(
            title="Unit test", description="d",
            creator=customer, assignee=active_agent, status="in_progress",
        )
        # Forward: in_progress → waiting → valid
        s = TicketUpdateSerializer(ticket, data={"status": "waiting"}, partial=True)
        assert s.is_valid(), f"Expected valid: {s.errors}"

        # Backward: in_progress → open → invalid
        s2 = TicketUpdateSerializer(ticket, data={"status": "open"}, partial=True)
        assert not s2.is_valid(), "Expected invalid for backward transition"
        assert "status" in s2.errors
        print("[PASS] Serializer unit: forward valid, backward raises ValidationError")
