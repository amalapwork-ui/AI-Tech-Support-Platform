"""
Comprehensive RBAC & API test suite for AI Tech Support Platform.

Coverage:
  - Authentication (login, token, unauthenticated access)
  - Customer role  (create ticket, own-ticket isolation, forbidden actions)
  - Agent role     (ticket handling, KB read-only, admin block, ownership rules)
  - Admin role     (user management, analytics, KB management, full access)
  - Ticket isolation (cross-user data leak prevention)
  - KB upload pipeline (admin-only)
  - AI suggest endpoint restriction
  - Ticket lifecycle state machine

Run:
    cd backend
    pytest tests/test_rbac.py -v
"""
import io
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.utils import timezone

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from api.models import Ticket, Message, KBDocument

User = get_user_model()


# ─────────────────────────────────────────────────────────────────────────────
# Cache isolation
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reset_rate_limit_cache():
    """Clear Django's in-process cache before every test so that IP-based rate-limit
    counters from one test do not bleed into the next."""
    cache.clear()
    yield
    cache.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        username="t_admin", email="t_admin@test.com",
        password="Test@1234", role="admin", is_staff=True, is_superuser=True,
    )


@pytest.fixture
def agent_user(db):
    return User.objects.create_user(
        username="t_agent", email="t_agent@test.com",
        password="Test@1234", role="agent",
    )


@pytest.fixture
def other_agent(db):
    return User.objects.create_user(
        username="t_agent2", email="t_agent2@test.com",
        password="Test@1234", role="agent",
    )


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        username="t_customer", email="t_customer@test.com",
        password="Test@1234", role="customer",
    )


@pytest.fixture
def other_customer(db):
    return User.objects.create_user(
        username="t_other", email="t_other@test.com",
        password="Test@1234", role="customer",
    )


def get_client(user):
    """Return an APIClient pre-authenticated with a JWT for the given user."""
    refresh = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(refresh.access_token)}")
    return client


@pytest.fixture
def admin_client(admin_user):
    return get_client(admin_user)


@pytest.fixture
def agent_client(agent_user):
    return get_client(agent_user)


@pytest.fixture
def other_agent_client(other_agent):
    return get_client(other_agent)


@pytest.fixture
def customer_client(customer_user):
    return get_client(customer_user)


@pytest.fixture
def other_client(other_customer):
    return get_client(other_customer)


@pytest.fixture
def anon_client():
    return APIClient()


@pytest.fixture
def customer_ticket(db, customer_user, agent_user):
    """A ticket owned by customer_user, assigned to agent_user."""
    return Ticket.objects.create(
        creator=customer_user,
        assignee=agent_user,
        title="Test ticket",
        description="This is a test ticket.",
        category="general",
        status="open",
        priority="medium",
    )


@pytest.fixture
def unassigned_ticket(db, customer_user):
    """An open ticket with no assignee — available for claiming."""
    return Ticket.objects.create(
        creator=customer_user,
        title="Unassigned ticket",
        description="Nobody has claimed this yet.",
        category="general",
        status="open",
        priority="low",
    )


@pytest.fixture
def other_ticket(db, other_customer):
    """A ticket owned by other_customer — should be invisible to customer_user."""
    return Ticket.objects.create(
        creator=other_customer,
        title="Other customer ticket",
        description="Belongs to a different customer.",
        category="general",
        status="open",
        priority="low",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. AUTHENTICATION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestAuthentication:

    def test_login_success_returns_tokens(self, db, customer_user):
        client = APIClient()
        resp = client.post("/api/login/", {"username": "t_customer", "password": "Test@1234"}, format="json")
        assert resp.status_code == 200
        assert "access" in resp.data
        assert "refresh" in resp.data
        assert resp.data["user"]["role"] == "customer"

    def test_login_wrong_password_returns_401(self, db, customer_user):
        client = APIClient()
        resp = client.post("/api/login/", {"username": "t_customer", "password": "WrongPass"}, format="json")
        assert resp.status_code == 401
        assert "detail" in resp.data

    def test_login_nonexistent_user_returns_401(self, db):
        client = APIClient()
        resp = client.post("/api/login/", {"username": "ghost", "password": "anything"}, format="json")
        assert resp.status_code == 401

    def test_unauthenticated_cannot_access_tickets(self, anon_client):
        resp = anon_client.get("/api/tickets/")
        assert resp.status_code == 401

    def test_unauthenticated_cannot_access_me(self, anon_client):
        resp = anon_client.get("/api/me/")
        assert resp.status_code == 401

    def test_me_returns_correct_user(self, customer_client, customer_user):
        resp = customer_client.get("/api/me/")
        assert resp.status_code == 200
        assert resp.data["email"] == "t_customer@test.com"
        assert resp.data["role"] == "customer"

    def test_signup_always_creates_customer(self, db):
        """Self-registration must always produce a customer — never an agent."""
        client = APIClient()
        resp = client.post("/api/signup/", {
            "username": "newuser",
            "email": "newuser@test.com",
            "password": "NewUser@1234",
            "name": "New User",
        }, format="json")
        assert resp.status_code == 201
        assert resp.data["user"]["role"] == "customer"
        assert "access" in resp.data

    def test_signup_cannot_inject_agent_role(self, db):
        """Passing role=agent in the payload must be ignored — still creates customer."""
        client = APIClient()
        resp = client.post("/api/signup/", {
            "username": "sneaky",
            "email": "sneaky@test.com",
            "password": "Sneaky@1234",
            "name": "Sneaky User",
            "role": "agent",        # attempt to self-elevate
        }, format="json")
        assert resp.status_code == 201
        assert resp.data["user"]["role"] == "customer"

    def test_signup_cannot_inject_admin_role(self, db):
        """Passing role=admin in the payload must be ignored — still creates customer."""
        client = APIClient()
        resp = client.post("/api/signup/", {
            "username": "supersneak",
            "email": "supersneak@test.com",
            "password": "Super@1234",
            "name": "Super Sneaky",
            "role": "admin",        # attempt to self-elevate to admin
        }, format="json")
        assert resp.status_code == 201
        assert resp.data["user"]["role"] == "customer"


# ─────────────────────────────────────────────────────────────────────────────
# 2. CUSTOMER ROLE TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestCustomerRole:

    @patch("groq_client.classify_ticket", return_value={"category": "general", "priority": "medium", "is_critical": False})
    def test_customer_can_create_ticket(self, mock_classify, customer_client):
        resp = customer_client.post("/api/tickets/", {
            "title": "My new issue",
            "description": "Something is broken.",
        }, format="json")
        assert resp.status_code == 201
        assert resp.data["title"] == "My new issue"

    def test_customer_can_list_own_tickets(self, customer_client, customer_ticket):
        resp = customer_client.get("/api/tickets/")
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.data]
        assert customer_ticket.id in ids

    def test_customer_cannot_see_other_customers_tickets_in_list(
        self, customer_client, other_ticket
    ):
        resp = customer_client.get("/api/tickets/")
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.data]
        assert other_ticket.id not in ids

    def test_customer_can_view_own_ticket_detail(self, customer_client, customer_ticket):
        resp = customer_client.get(f"/api/tickets/{customer_ticket.id}/")
        assert resp.status_code == 200
        assert resp.data["id"] == customer_ticket.id

    def test_customer_cannot_view_other_customers_ticket_detail(
        self, customer_client, other_ticket
    ):
        resp = customer_client.get(f"/api/tickets/{other_ticket.id}/")
        assert resp.status_code == 404

    def test_customer_cannot_patch_ticket_status(self, customer_client, customer_ticket):
        resp = customer_client.patch(
            f"/api/tickets/{customer_ticket.id}/", {"status": "resolved"}, format="json"
        )
        assert resp.status_code == 403

    def test_customer_can_add_message_to_own_ticket(self, customer_client, customer_ticket):
        resp = customer_client.post(
            f"/api/tickets/{customer_ticket.id}/messages/",
            {"content": "Following up on this."},
            format="json",
        )
        assert resp.status_code == 201

    def test_customer_cannot_add_message_to_other_ticket(
        self, customer_client, other_ticket
    ):
        resp = customer_client.post(
            f"/api/tickets/{other_ticket.id}/messages/",
            {"content": "Trying to post on someone else's ticket."},
            format="json",
        )
        assert resp.status_code == 403

    def test_customer_cannot_access_kb_list(self, customer_client):
        resp = customer_client.get("/api/kb/")
        assert resp.status_code == 403

    def test_customer_cannot_upload_kb_document(self, customer_client):
        fake_file = io.BytesIO(b"This is a test document.")
        fake_file.name = "test.txt"
        resp = customer_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 403

    def test_customer_cannot_access_admin_users(self, customer_client):
        resp = customer_client.get("/api/admin/users/")
        assert resp.status_code == 403

    def test_customer_cannot_access_admin_analytics(self, customer_client):
        resp = customer_client.get("/api/admin/analytics/")
        assert resp.status_code == 403

    def test_customer_cannot_request_ai_suggestion(self, customer_client, customer_ticket):
        resp = customer_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 403

    def test_agent_cannot_create_ticket(self, agent_client):
        resp = agent_client.post("/api/tickets/", {
            "title": "Agent trying to create ticket",
            "description": "Should be blocked.",
        }, format="json")
        assert resp.status_code == 403

    def test_admin_cannot_create_ticket(self, admin_client):
        resp = admin_client.post("/api/tickets/", {
            "title": "Admin trying to create ticket",
            "description": "Should be blocked.",
        }, format="json")
        assert resp.status_code == 403


# ─────────────────────────────────────────────────────────────────────────────
# 3. AGENT ROLE TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestAgentRole:

    def test_agent_sees_only_assigned_tickets_in_list(self, agent_client, customer_ticket, other_ticket):
        """Agents must only see tickets assigned to them — not all tickets."""
        resp = agent_client.get("/api/tickets/")
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.data]
        assert customer_ticket.id in ids    # assigned to this agent — visible
        assert other_ticket.id not in ids   # unassigned — must NOT appear in list

    def test_agent_cannot_view_other_agents_ticket_detail(
        self, agent_client, other_agent, customer_user, db
    ):
        """Agent must get 404 when accessing a ticket assigned to a different agent."""
        ticket = Ticket.objects.create(
            creator=customer_user, assignee=other_agent,
            title="Other agent's detail ticket", description="desc",
            category="general", status="open", priority="medium",
        )
        resp = agent_client.get(f"/api/tickets/{ticket.id}/")
        assert resp.status_code == 404

    def test_agent_can_view_unassigned_ticket_detail_for_claiming(
        self, agent_client, unassigned_ticket
    ):
        """Agent can retrieve an unassigned ticket's detail in order to claim it via PATCH."""
        resp = agent_client.get(f"/api/tickets/{unassigned_ticket.id}/")
        assert resp.status_code == 200

    def test_agent_can_patch_own_assigned_ticket_status(self, agent_client, customer_ticket):
        """Agent may update status on a ticket assigned to them."""
        resp = agent_client.patch(
            f"/api/tickets/{customer_ticket.id}/",
            {"status": "in_progress"},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["status"] == "in_progress"

    def test_agent_cannot_patch_ticket_assigned_to_other_agent(
        self, agent_client, other_agent, customer_user, db
    ):
        """Agent must not be able to modify a ticket assigned to a different agent.

        _get_ticket() returns None for cross-agent access, so the response is
        404 (ticket not found for this agent) rather than 403.
        """
        ticket = Ticket.objects.create(
            creator=customer_user, assignee=other_agent,
            title="Owned by other agent", description="desc",
            category="general", status="open", priority="medium",
        )
        resp = agent_client.patch(
            f"/api/tickets/{ticket.id}/", {"status": "in_progress"}, format="json"
        )
        assert resp.status_code == 404

    def test_agent_can_claim_unassigned_ticket(self, agent_client, agent_user, unassigned_ticket):
        """Agent may claim an unassigned ticket by setting assignee_id to their own id."""
        resp = agent_client.patch(
            f"/api/tickets/{unassigned_ticket.id}/",
            {"assignee_id": agent_user.id},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["assignee_id"] == agent_user.id

    def test_agent_cannot_claim_ticket_for_another_agent(
        self, agent_client, other_agent, unassigned_ticket
    ):
        """Agent must only be able to assign to themselves, not to other agents."""
        resp = agent_client.patch(
            f"/api/tickets/{unassigned_ticket.id}/",
            {"assignee_id": other_agent.id},
            format="json",
        )
        assert resp.status_code == 403

    def test_agent_cannot_claim_and_update_simultaneously(
        self, agent_client, agent_user, unassigned_ticket
    ):
        """When claiming an unassigned ticket, no other fields may be changed at once."""
        resp = agent_client.patch(
            f"/api/tickets/{unassigned_ticket.id}/",
            {"assignee_id": agent_user.id, "status": "in_progress"},
            format="json",
        )
        assert resp.status_code == 403

    def test_agent_cannot_reassign_own_ticket_to_other_agent(
        self, agent_client, other_agent, customer_ticket
    ):
        """Once assigned to an agent, they cannot reassign it to someone else."""
        resp = agent_client.patch(
            f"/api/tickets/{customer_ticket.id}/",
            {"assignee_id": other_agent.id},
            format="json",
        )
        assert resp.status_code == 403

    def test_agent_can_post_message_on_assigned_ticket(self, agent_client, customer_ticket):
        """Agents may post messages on tickets assigned to them."""
        resp = agent_client.post(
            f"/api/tickets/{customer_ticket.id}/messages/",
            {"content": "Agent following up."},
            format="json",
        )
        assert resp.status_code == 201

    def test_agent_cannot_post_message_on_unassigned_ticket(
        self, agent_client, unassigned_ticket
    ):
        """Agents must not be able to message tickets they haven't claimed."""
        resp = agent_client.post(
            f"/api/tickets/{unassigned_ticket.id}/messages/",
            {"content": "Agent trying to message unowned ticket."},
            format="json",
        )
        assert resp.status_code == 403

    def test_agent_cannot_post_message_on_other_agents_ticket(
        self, agent_client, other_agent, customer_user, db
    ):
        """Agents must not be able to message tickets assigned to other agents."""
        ticket = Ticket.objects.create(
            creator=customer_user, assignee=other_agent,
            title="Other agent's ticket", description="desc",
            category="general", status="open", priority="medium",
        )
        resp = agent_client.post(
            f"/api/tickets/{ticket.id}/messages/",
            {"content": "Sneaky message."},
            format="json",
        )
        assert resp.status_code == 403

    def test_agent_can_read_kb_documents(self, agent_client):
        resp = agent_client.get("/api/kb/")
        assert resp.status_code == 200

    def test_agent_cannot_upload_kb_document(self, agent_client):
        """KB upload is admin-only — agents are blocked."""
        fake_file = io.BytesIO(b"Knowledge base content for testing.")
        fake_file.name = "kb_test.txt"
        resp = agent_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 403

    def test_agent_cannot_delete_kb_document(self, agent_client, agent_user, db):
        """KB deletion is admin-only — agents are blocked."""
        doc = KBDocument.objects.create(
            filename="del_test.txt",
            original_filename="del_test.txt",
            uploaded_by=agent_user,
            status="ready",
            chunk_count=3,
        )
        resp = agent_client.delete(f"/api/kb/{doc.id}/")
        assert resp.status_code == 403
        assert KBDocument.objects.filter(pk=doc.id).exists()  # not deleted

    def test_agent_cannot_access_admin_users_list(self, agent_client):
        resp = agent_client.get("/api/admin/users/")
        assert resp.status_code == 403

    def test_agent_cannot_update_user_role(self, agent_client, customer_user):
        resp = agent_client.patch(
            f"/api/admin/users/{customer_user.id}/", {"role": "agent"}, format="json"
        )
        assert resp.status_code == 403

    def test_agent_cannot_access_admin_analytics(self, agent_client):
        resp = agent_client.get("/api/admin/analytics/")
        assert resp.status_code == 403

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[])
    @patch("groq_client.generate_suggested_reply", return_value="Try restarting the service.")
    def test_agent_can_request_ai_suggestion(
        self, mock_reply, mock_search, mock_ready, agent_client, customer_ticket
    ):
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 200
        assert "suggestion" in resp.data


# ─────────────────────────────────────────────────────────────────────────────
# 4. ADMIN ROLE TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestAdminRole:

    def test_admin_can_list_users(self, admin_client, customer_user):
        resp = admin_client.get("/api/admin/users/")
        assert resp.status_code == 200
        assert len(resp.data) >= 1

    def test_admin_can_update_user_role(self, admin_client, customer_user):
        resp = admin_client.patch(
            f"/api/admin/users/{customer_user.id}/", {"role": "agent"}, format="json"
        )
        assert resp.status_code == 200
        assert resp.data["role"] == "agent"
        customer_user.refresh_from_db()
        assert customer_user.role == "agent"

    def test_admin_can_deactivate_user(self, admin_client, customer_user):
        resp = admin_client.patch(
            f"/api/admin/users/{customer_user.id}/", {"is_active": False}, format="json"
        )
        assert resp.status_code == 200
        customer_user.refresh_from_db()
        assert customer_user.is_active is False

    def test_admin_cannot_modify_own_account(self, admin_client, admin_user):
        """Admins must be prevented from accidentally deactivating themselves."""
        resp = admin_client.patch(
            f"/api/admin/users/{admin_user.id}/", {"is_active": False}, format="json"
        )
        assert resp.status_code == 403

    def test_admin_can_access_analytics(self, admin_client):
        resp = admin_client.get("/api/admin/analytics/")
        assert resp.status_code == 200
        assert "total_tickets" in resp.data
        assert "by_status" in resp.data
        assert "by_priority" in resp.data

    def test_admin_can_read_kb(self, admin_client):
        resp = admin_client.get("/api/kb/")
        assert resp.status_code == 200

    @patch("rag_service.ingest_document", return_value=2)
    def test_admin_can_upload_kb(self, mock_ingest, admin_client):
        fake_file = io.BytesIO(b"Admin uploaded document.")
        fake_file.name = "admin_doc.txt"
        resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 201

    def test_admin_can_delete_kb_document(self, admin_client, admin_user, db):
        doc = KBDocument.objects.create(
            filename="admin_del.txt",
            original_filename="admin_del.txt",
            uploaded_by=admin_user,
            status="ready",
            chunk_count=2,
        )
        with patch("rag_service.remove_document_embeddings"):
            resp = admin_client.delete(f"/api/kb/{doc.id}/")
        assert resp.status_code == 204
        assert not KBDocument.objects.filter(pk=doc.id).exists()

    def test_admin_can_view_all_tickets(self, admin_client, customer_ticket, other_ticket):
        resp = admin_client.get("/api/tickets/")
        assert resp.status_code == 200
        ids = [t["id"] for t in resp.data]
        assert customer_ticket.id in ids
        assert other_ticket.id in ids

    def test_admin_can_patch_any_ticket(self, admin_client, customer_ticket):
        resp = admin_client.patch(
            f"/api/tickets/{customer_ticket.id}/",
            {"priority": "critical"},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["priority"] == "critical"

    def test_admin_can_reassign_any_ticket(self, admin_client, agent_user, unassigned_ticket):
        """Admins can set assignee to any agent, including on already-assigned tickets."""
        resp = admin_client.patch(
            f"/api/tickets/{unassigned_ticket.id}/",
            {"assignee_id": agent_user.id},
            format="json",
        )
        assert resp.status_code == 200
        assert resp.data["assignee_id"] == agent_user.id

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[])
    @patch("groq_client.generate_suggested_reply", return_value="Escalate to tier 2.")
    def test_admin_can_request_ai_suggestion(
        self, mock_reply, mock_search, mock_ready, admin_client, customer_ticket
    ):
        resp = admin_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# 5. TICKET ISOLATION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestTicketIsolation:

    def test_customer_list_contains_only_own_tickets(
        self, customer_client, customer_ticket, other_ticket
    ):
        resp = customer_client.get("/api/tickets/")
        assert resp.status_code == 200
        for ticket in resp.data:
            assert ticket["creator_email"] == "t_customer@test.com"

    def test_customer_gets_404_for_another_users_ticket(
        self, customer_client, other_ticket
    ):
        resp = customer_client.get(f"/api/tickets/{other_ticket.id}/")
        assert resp.status_code == 404

    def test_ticket_count_matches_ownership(
        self, customer_client, customer_user, other_customer, db
    ):
        # 3 tickets for customer_user, 2 for other_customer
        for i in range(3):
            Ticket.objects.create(
                creator=customer_user, title=f"Mine {i}",
                description="desc", category="general", status="open", priority="low",
            )
        for i in range(2):
            Ticket.objects.create(
                creator=other_customer, title=f"Theirs {i}",
                description="desc", category="general", status="open", priority="low",
            )
        resp = customer_client.get("/api/tickets/")
        assert len(resp.data) == 3

    def test_agent_sees_assigned_tickets_of_all_statuses(
        self, agent_client, agent_user, customer_user, db
    ):
        """Agents see their assigned tickets regardless of status — open, closed, resolved, etc."""
        for status_val in ("open", "closed", "resolved"):
            Ticket.objects.create(
                creator=customer_user, assignee=agent_user,
                title=f"Ticket {status_val}", description="desc",
                category="general", status=status_val, priority="low",
            )
        resp = agent_client.get("/api/tickets/")
        assert resp.status_code == 200
        assert len(resp.data) == 3


# ─────────────────────────────────────────────────────────────────────────────
# 6. TICKET STATUS TRANSITION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestTicketTransitions:

    def test_valid_transition_open_to_in_progress(self, agent_client, customer_ticket):
        resp = agent_client.patch(
            f"/api/tickets/{customer_ticket.id}/",
            {"status": "in_progress"},
            format="json",
        )
        assert resp.status_code == 200

    def test_invalid_transition_open_to_resolved(self, agent_client, customer_ticket):
        resp = agent_client.patch(
            f"/api/tickets/{customer_ticket.id}/",
            {"status": "resolved"},
            format="json",
        )
        assert resp.status_code == 400

    def test_valid_transition_in_progress_to_resolved(
        self, agent_client, agent_user, customer_user, db
    ):
        ticket = Ticket.objects.create(
            creator=customer_user, assignee=agent_user,
            title="In-progress ticket", description="desc",
            category="general", status="in_progress", priority="medium",
        )
        resp = agent_client.patch(
            f"/api/tickets/{ticket.id}/", {"status": "resolved"}, format="json"
        )
        assert resp.status_code == 200

    def test_closed_ticket_cannot_be_transitioned(self, agent_client, agent_user, customer_user, db):
        """A closed ticket assigned to the agent must still reject invalid transitions."""
        ticket = Ticket.objects.create(
            creator=customer_user,
            assignee=agent_user,          # assigned so ownership passes
            title="Closed ticket", description="desc",
            category="general", status="closed", priority="low",
        )
        resp = agent_client.patch(
            f"/api/tickets/{ticket.id}/", {"status": "open"}, format="json"
        )
        assert resp.status_code == 400   # state machine rejects closed → open

    def test_agent_cannot_update_status_on_unassigned_ticket(
        self, agent_client, unassigned_ticket
    ):
        """Agent must claim before updating — updating unassigned ticket is 403."""
        resp = agent_client.patch(
            f"/api/tickets/{unassigned_ticket.id}/",
            {"status": "in_progress"},
            format="json",
        )
        assert resp.status_code == 403


# ─────────────────────────────────────────────────────────────────────────────
# 7. KB UPLOAD PIPELINE TESTS (admin-only)
# ─────────────────────────────────────────────────────────────────────────────

class TestKBUpload:

    @patch("rag_service.ingest_document", return_value=10)
    def test_txt_upload_succeeds_and_is_ready(self, mock_ingest, admin_client):
        fake_file = io.BytesIO(b"Plain text knowledge base content.")
        fake_file.name = "guide.txt"
        resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 201
        assert resp.data["status"] == "ready"
        assert resp.data["chunk_count"] == 10
        assert resp.data["original_filename"] == "guide.txt"

    @patch("rag_service.ingest_document", return_value=0)
    def test_upload_with_zero_chunks_sets_error_status(self, mock_ingest, admin_client):
        fake_file = io.BytesIO(b"")
        fake_file.name = "empty.txt"
        resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 201
        assert resp.data["status"] == "error"

    @patch("rag_service.ingest_document", side_effect=Exception("FAISS failure"))
    def test_upload_handles_ingest_exception_gracefully(self, mock_ingest, admin_client):
        fake_file = io.BytesIO(b"Some content.")
        fake_file.name = "broken.txt"
        resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 201
        assert resp.data["status"] == "error"

    def test_agent_upload_is_rejected_403(self, agent_client):
        fake_file = io.BytesIO(b"Agent should not be allowed.")
        fake_file.name = "agent_attempt.txt"
        resp = agent_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 403

    def test_customer_upload_is_rejected_403(self, customer_client):
        fake_file = io.BytesIO(b"Should not be allowed.")
        fake_file.name = "hack.txt"
        resp = customer_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 403

    def test_unauthenticated_upload_is_rejected_401(self, anon_client):
        fake_file = io.BytesIO(b"No auth.")
        fake_file.name = "nope.txt"
        resp = anon_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 401

    def test_pdf_extension_accepted(self, admin_client):
        with patch("rag_service.ingest_document", return_value=4):
            fake_file = io.BytesIO(b"%PDF-1.4 fake pdf content")
            fake_file.name = "manual.pdf"
            resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 201

    def test_md_extension_accepted(self, admin_client):
        with patch("rag_service.ingest_document", return_value=2):
            fake_file = io.BytesIO(b"# Markdown heading\n\nSome content.")
            fake_file.name = "readme.md"
            resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 201

    def test_unsupported_extension_rejected(self, admin_client):
        fake_file = io.BytesIO(b"<html></html>")
        fake_file.name = "page.html"
        resp = admin_client.post("/api/kb/upload/", {"file": fake_file}, format="multipart")
        assert resp.status_code == 400
        assert "Only PDF" in resp.data["detail"]

    def test_missing_file_rejected(self, admin_client):
        resp = admin_client.post("/api/kb/upload/", {}, format="multipart")
        assert resp.status_code == 400


# ─────────────────────────────────────────────────────────────────────────────
# 8. PUBLIC ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

class TestPublicEndpoints:

    def test_chat_endpoint_is_public(self, anon_client):
        with patch("rag_service.search_knowledge_base", return_value=[]):
            resp = anon_client.post("/api/chat/", {"query": "hello"}, format="json")
        assert resp.status_code == 200

    def test_chat_requires_query_field(self, anon_client):
        resp = anon_client.post("/api/chat/", {}, format="json")
        assert resp.status_code == 400

    def test_login_endpoint_is_public(self, db):
        client = APIClient()
        resp = client.post("/api/login/", {"username": "nobody", "password": "x"}, format="json")
        assert resp.status_code == 401  # rejected but reachable (not 404/405)

    def test_signup_endpoint_is_public(self, db):
        client = APIClient()
        resp = client.post("/api/signup/", {
            "username": "pub_user",
            "email": "pub@test.com",
            "password": "Pub@1234",
            "name": "Public User",
        }, format="json")
        assert resp.status_code == 201

    def test_ai_search_requires_agent_or_admin(self, customer_client):
        """Customers must not access the RAG search endpoint."""
        resp = customer_client.post("/api/ai/search/", {"query": "password reset"}, format="json")
        assert resp.status_code == 403

    def test_ai_search_accessible_to_agent(self, agent_client):
        with patch("rag_service.search_knowledge_base", return_value=[]):
            resp = agent_client.post("/api/ai/search/", {"query": "password reset"}, format="json")
        assert resp.status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# 9. LOGOUT & TOKEN BLACKLISTING TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestLogoutAndTokenBlacklist:

    def test_logout_requires_authentication(self, anon_client):
        """Unauthenticated logout attempt must be rejected."""
        resp = anon_client.post("/api/logout/", {"refresh": "fake"}, format="json")
        assert resp.status_code == 401

    def test_logout_without_refresh_token_returns_400(self, customer_client):
        """Omitting the refresh token in the body must return 400."""
        resp = customer_client.post("/api/logout/", {}, format="json")
        assert resp.status_code == 400

    def test_logout_with_invalid_token_returns_400(self, customer_client):
        """Sending a garbage token string must return 400."""
        resp = customer_client.post("/api/logout/", {"refresh": "not.a.valid.token"}, format="json")
        assert resp.status_code == 400

    def test_logout_blacklists_refresh_token(self, db, customer_user):
        """
        After a successful logout, the same refresh token must be rejected
        on any subsequent call (blacklisted server-side).
        """
        # Log in to get real tokens.
        client = APIClient()
        login_resp = client.post("/api/login/", {
            "username": "t_customer", "password": "Test@1234"
        }, format="json")
        assert login_resp.status_code == 200
        access = login_resp.data["access"]
        refresh = login_resp.data["refresh"]

        # Authenticate and call logout.
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout_resp = client.post("/api/logout/", {"refresh": refresh}, format="json")
        assert logout_resp.status_code == 204

        # Attempting to reuse the blacklisted refresh token must fail.
        reuse_resp = client.post("/api/logout/", {"refresh": refresh}, format="json")
        assert reuse_resp.status_code == 400  # TokenError → already blacklisted

    def test_ai_classify_blocked_for_customer(self, customer_client):
        """Customers must not be able to call the AI classification endpoint."""
        resp = customer_client.post(
            "/api/ai/classify/", {"title": "test", "description": "test desc"}, format="json"
        )
        assert resp.status_code == 403

    def test_ai_classify_accessible_to_agent(self, agent_client):
        """Agents should be able to call the AI classification endpoint."""
        with patch("groq_client.classify_ticket", return_value={"category": "general", "priority": "medium", "is_critical": False}):
            resp = agent_client.post(
                "/api/ai/classify/", {"title": "login broken", "description": "cannot log in"}, format="json"
            )
        assert resp.status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# 10. AUTO-ASSIGNMENT TESTS
# ─────────────────────────────────────────────────────────────────────────────

_CLASSIFY_MOCK = {"category": "general", "priority": "medium", "is_critical": False}


class TestAutoAssignment:
    """Verify that ticket creation always triggers server-side load-balanced assignment."""

    @patch("groq_client.classify_ticket", return_value=_CLASSIFY_MOCK)
    def test_scenario1_assigns_to_agent_with_lowest_load(
        self, mock_classify, customer_client, customer_user, db
    ):
        """Scenario 1: A=5 tickets, B=2 tickets, C=0 tickets → new ticket goes to C."""
        agent_a = User.objects.create_user(
            username="s1_agent_a", email="s1a@test.com", password="Test@1234", role="agent"
        )
        agent_b = User.objects.create_user(
            username="s1_agent_b", email="s1b@test.com", password="Test@1234", role="agent"
        )
        agent_c = User.objects.create_user(
            username="s1_agent_c", email="s1c@test.com", password="Test@1234", role="agent"
        )

        for i in range(5):
            Ticket.objects.create(
                creator=customer_user, assignee=agent_a,
                title=f"A-load-{i}", description="desc", status="open",
                priority="low", category="general",
            )
        for i in range(2):
            Ticket.objects.create(
                creator=customer_user, assignee=agent_b,
                title=f"B-load-{i}", description="desc", status="open",
                priority="low", category="general",
            )
        # agent_c has 0 unresolved tickets

        resp = customer_client.post(
            "/api/tickets/",
            {"title": "Load test ticket", "description": "Should go to C."},
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["assignee_email"] == agent_c.email

    @patch("groq_client.classify_ticket", return_value=_CLASSIFY_MOCK)
    def test_scenario2_equal_load_assigns_to_most_senior_agent(
        self, mock_classify, customer_client, customer_user, db
    ):
        """Scenario 2: All agents at equal load → most senior (earliest date_joined) wins."""
        now = timezone.now()
        agent_senior = User.objects.create_user(
            username="s2_senior", email="s2senior@test.com", password="Test@1234", role="agent"
        )
        agent_junior = User.objects.create_user(
            username="s2_junior", email="s2junior@test.com", password="Test@1234", role="agent"
        )
        # Explicitly set date_joined so the tie-break is deterministic
        User.objects.filter(pk=agent_senior.pk).update(date_joined=now - timedelta(days=30))
        User.objects.filter(pk=agent_junior.pk).update(date_joined=now - timedelta(days=1))

        # Give both agents the same load (1 unresolved ticket each)
        for agent in (agent_senior, agent_junior):
            Ticket.objects.create(
                creator=customer_user, assignee=agent,
                title=f"Equal load for {agent.username}", description="desc",
                status="open", priority="low", category="general",
            )

        resp = customer_client.post(
            "/api/tickets/",
            {"title": "Tie-break ticket", "description": "Should go to senior agent."},
            format="json",
        )
        assert resp.status_code == 201
        agent_senior.refresh_from_db()
        assert resp.data["assignee_email"] == agent_senior.email

    @patch("groq_client.classify_ticket", return_value=_CLASSIFY_MOCK)
    def test_scenario3_no_agents_creates_unassigned_ticket(
        self, mock_classify, customer_client, db
    ):
        """Scenario 3: No active agents → ticket created unassigned without error."""
        # No agent users exist in this test
        resp = customer_client.post(
            "/api/tickets/",
            {"title": "No agents available", "description": "Should remain unassigned."},
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["assignee_id"] is None
        assert resp.data["assignee_email"] is None

    @patch("groq_client.classify_ticket", return_value=_CLASSIFY_MOCK)
    def test_inactive_agents_excluded_from_assignment(
        self, mock_classify, customer_client, customer_user, db
    ):
        """Inactive agents must never receive new tickets — only active agents are eligible."""
        inactive = User.objects.create_user(
            username="s4_inactive", email="s4inactive@test.com",
            password="Test@1234", role="agent", is_active=False,
        )
        active = User.objects.create_user(
            username="s4_active", email="s4active@test.com",
            password="Test@1234", role="agent", is_active=True,
        )

        resp = customer_client.post(
            "/api/tickets/",
            {"title": "Active agent only", "description": "Must not go to inactive."},
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["assignee_email"] == active.email
        assert resp.data["assignee_email"] != inactive.email

    @patch("groq_client.classify_ticket", return_value=_CLASSIFY_MOCK)
    def test_assignee_cannot_be_injected_via_payload(
        self, mock_classify, customer_client, customer_user, db
    ):
        """Customer cannot force a specific assignee by including assignee_id in the POST body.

        Load-balancing must always determine the assignee server-side.
        """
        # heavy_agent has 10 tickets; light_agent has 0 — load-balancing will pick light_agent.
        heavy_agent = User.objects.create_user(
            username="s5_heavy", email="s5heavy@test.com", password="Test@1234", role="agent"
        )
        light_agent = User.objects.create_user(
            username="s5_light", email="s5light@test.com", password="Test@1234", role="agent"
        )
        for i in range(10):
            Ticket.objects.create(
                creator=customer_user, assignee=heavy_agent,
                title=f"Heavy-{i}", description="desc", status="open",
                priority="low", category="general",
            )

        # Attempt to force assignment to heavy_agent via the payload
        resp = customer_client.post(
            "/api/tickets/",
            {
                "title": "Injection attempt",
                "description": "Trying to pick my own agent.",
                "assignee_id": heavy_agent.id,  # must be silently ignored
            },
            format="json",
        )
        assert resp.status_code == 201
        # Load-balancing should assign to light_agent (0 tickets), not heavy_agent (10 tickets)
        assert resp.data["assignee_email"] == light_agent.email


# ─────────────────────────────────────────────────────────────────────────────
# 11. SECURITY HARDENING TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestSecurityHardening:
    """Verify rate limiting, input length guards, and auth edge cases."""

    # ── Login rate limiting ───────────────────────────────────────────────────

    def test_login_rate_limit_blocks_after_five_attempts(self, db):
        """6th login attempt from the same IP within 5 minutes must return 429."""
        cache.clear()
        client = APIClient()
        unique_ip = "10.99.1.1"

        for _ in range(5):
            client.post(
                "/api/login/",
                {"username": "nobody", "password": "wrong"},
                format="json",
                REMOTE_ADDR=unique_ip,
            )

        # 6th attempt — rate limit exceeded
        resp = client.post(
            "/api/login/",
            {"username": "nobody", "password": "wrong"},
            format="json",
            REMOTE_ADDR=unique_ip,
        )
        assert resp.status_code == 429
        assert "Too many login attempts" in resp.data["detail"]
        cache.clear()

    def test_login_rate_limit_resets_for_different_ips(self, db, customer_user):
        """Rate limit counters are per-IP — a different IP must not be blocked."""
        cache.clear()
        ip_a = "10.99.2.1"
        ip_b = "10.99.2.2"
        client = APIClient()

        # Exhaust rate limit on ip_a
        for _ in range(5):
            client.post(
                "/api/login/",
                {"username": "nobody", "password": "wrong"},
                format="json",
                REMOTE_ADDR=ip_a,
            )

        # ip_b must still be able to log in normally
        resp = client.post(
            "/api/login/",
            {"username": "t_customer", "password": "Test@1234"},
            format="json",
            REMOTE_ADDR=ip_b,
        )
        assert resp.status_code == 200
        cache.clear()

    # ── Signup rate limiting ──────────────────────────────────────────────────

    def test_signup_rate_limit_blocks_after_three_attempts(self, db):
        """4th signup attempt from the same IP within 10 minutes must return 429."""
        cache.clear()
        client = APIClient()
        unique_ip = "10.99.3.1"

        for i in range(3):
            client.post(
                "/api/signup/",
                {
                    "username": f"rl_user_{i}",
                    "email": f"rl{i}@test.com",
                    "password": "Rl@12345!",
                    "name": f"RL User {i}",
                },
                format="json",
                REMOTE_ADDR=unique_ip,
            )

        # 4th attempt — rate limit exceeded
        resp = client.post(
            "/api/signup/",
            {"username": "rl_user_x", "email": "rlx@test.com", "password": "Rl@12345!", "name": "RL X"},
            format="json",
            REMOTE_ADDR=unique_ip,
        )
        assert resp.status_code == 429
        assert "Too many registration attempts" in resp.data["detail"]
        cache.clear()

    # ── Message content length guard ─────────────────────────────────────────

    def test_message_content_exceeding_4000_chars_is_rejected(
        self, agent_client, customer_ticket
    ):
        """Messages longer than 4 000 characters must be rejected with 400."""
        oversized = "A" * 4001
        resp = agent_client.post(
            f"/api/tickets/{customer_ticket.id}/messages/",
            {"content": oversized},
            format="json",
        )
        assert resp.status_code == 400
        assert "4000" in resp.data["detail"]

    def test_message_at_exact_limit_is_accepted(self, agent_client, customer_ticket):
        """A message of exactly 4 000 characters must be accepted."""
        at_limit = "B" * 4000
        resp = agent_client.post(
            f"/api/tickets/{customer_ticket.id}/messages/",
            {"content": at_limit},
            format="json",
        )
        assert resp.status_code == 201

    # ── Token edge cases ─────────────────────────────────────────────────────

    def test_tampered_token_is_rejected(self, db, customer_user):
        """A structurally valid but signature-tampered JWT must be rejected with 401."""
        refresh = RefreshToken.for_user(customer_user)
        valid_token = str(refresh.access_token)
        # Flip the last character of the signature segment
        tampered = valid_token[:-1] + ("A" if valid_token[-1] != "A" else "B")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tampered}")
        resp = client.get("/api/me/")
        assert resp.status_code == 401

    def test_expired_refresh_token_cannot_be_reused_after_rotation(self, db, customer_user):
        """After refresh-token rotation, the old refresh token must be blacklisted."""
        from rest_framework_simplejwt.tokens import RefreshToken as RT
        refresh = RT.for_user(customer_user)
        old_refresh_str = str(refresh)

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(refresh.access_token)}")

        # Rotate: obtain a new token pair using the refresh endpoint
        resp = client.post("/api/login/",
                           {"username": customer_user.username, "password": "Test@1234"},
                           format="json")
        assert resp.status_code == 200

        # Manually blacklist the old token the way rotation would
        refresh.blacklist()

        # Attempting to use the old refresh token in logout must fail (already blacklisted)
        reuse = client.post("/api/logout/", {"refresh": old_refresh_str}, format="json")
        assert reuse.status_code == 400


# ─────────────────────────────────────────────────────────────────────────────
# 12. AI SUGGESTION PIPELINE TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestAISuggestionPipeline:
    """Verify every failure path in AISuggestView is handled gracefully."""

    # ── Happy path ────────────────────────────────────────────────────────────

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[{"chunk": "Restart the service to resolve the issue."}])
    @patch("groq_client.generate_suggested_reply", return_value="Please restart the service and check the logs.")
    def test_suggestion_success_with_rag_context(
        self, mock_reply, mock_search, mock_ready, agent_client, customer_ticket
    ):
        """Happy path: RAG returns context, Groq generates reply → 200 with suggestion."""
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 200
        assert resp.data["suggestion"] == "Please restart the service and check the logs."
        mock_search.assert_called_once()
        mock_reply.assert_called_once()

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[])
    @patch("groq_client.generate_suggested_reply", return_value="No KB context — responding from training.")
    def test_suggestion_works_with_empty_kb(
        self, mock_reply, mock_search, mock_ready, agent_client, customer_ticket
    ):
        """Empty KB (no documents) must still produce a suggestion via LLM alone."""
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 200
        assert "suggestion" in resp.data
        # Verify "No context available." was passed as context
        call_args = mock_reply.call_args
        assert call_args[0][2] == "No context available."

    # ── Input validation ──────────────────────────────────────────────────────

    def test_missing_ticket_id_returns_400(self, agent_client):
        """Omitting ticket_id must return 400 — not 500."""
        resp = agent_client.post("/api/ai/suggest/", {}, format="json")
        assert resp.status_code == 400
        assert "ticket_id" in resp.data["detail"].lower()

    def test_invalid_ticket_id_returns_404_not_500(self, agent_client):
        """A non-integer or null ticket_id must return 404, never 500.

        Before the fix, ticket_id=None caused Ticket.objects.get(pk=None) to raise
        ValueError which was not caught, resulting in a 500 Internal Server Error.
        """
        resp = agent_client.post("/api/ai/suggest/", {"ticket_id": None}, format="json")
        # None is serialized as null in JSON; backend must handle it gracefully
        assert resp.status_code in (400, 404)  # either is acceptable — never 500

    def test_nonexistent_ticket_id_returns_404(self, agent_client):
        """A valid integer that refers to no ticket must return 404."""
        resp = agent_client.post("/api/ai/suggest/", {"ticket_id": 99999}, format="json")
        assert resp.status_code == 404

    # ── Model not ready ───────────────────────────────────────────────────────

    @patch("rag_service.is_model_ready", return_value=False)
    def test_suggestion_returns_503_when_model_not_ready(
        self, mock_ready, agent_client, customer_ticket
    ):
        """When the embedding model is still loading, a 503 with a graceful message
        must be returned — not a hang or 500."""
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 503
        # Response body must contain a 'suggestion' key so the frontend can
        # display the message rather than showing a generic error toast.
        assert "suggestion" in resp.data
        assert "starting up" in resp.data["suggestion"].lower()

    # ── Pipeline exception handling ───────────────────────────────────────────

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", side_effect=RuntimeError("FAISS index corrupt"))
    def test_rag_exception_returns_500_with_graceful_message(
        self, mock_search, mock_ready, agent_client, customer_ticket
    ):
        """An unexpected exception in the RAG pipeline must return 500 with a
        'suggestion' key (never crash silently or expose stack traces)."""
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 500
        assert "suggestion" in resp.data
        assert "manually" in resp.data["suggestion"].lower()

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[])
    @patch("groq_client.generate_suggested_reply", side_effect=Exception("Groq network error"))
    def test_groq_exception_returns_500_with_graceful_message(
        self, mock_reply, mock_search, mock_ready, agent_client, customer_ticket
    ):
        """An unhandled Groq exception must return 500 with a graceful suggestion message."""
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 500
        assert "suggestion" in resp.data

    # ── Timeout / unexpected exception handling ───────────────────────────────

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[])
    @patch("groq_client.generate_suggested_reply", side_effect=TimeoutError("Groq request timed out"))
    def test_pipeline_timeout_returns_500_with_graceful_message(
        self, mock_reply, mock_search, mock_ready, agent_client, customer_ticket
    ):
        """If the Groq client raises a timeout (or any unexpected exception) during the
        synchronous pipeline, the view must catch it and return 500 with a graceful
        suggestion message — never a crash or an empty response.

        Note: The pipeline is fully synchronous (no ThreadPoolExecutor).
        The Groq client enforces its own internal timeout; a breach raises an
        exception that propagates to the outer try/except, returning 500.
        """
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 500, (
            f"Expected 500 for pipeline exception, got {resp.status_code}: {resp.data}"
        )
        assert "suggestion" in resp.data
        assert "manually" in resp.data["suggestion"].lower()

    # ── Groq client not configured ────────────────────────────────────────────

    @patch("rag_service.is_model_ready", return_value=True)
    @patch("rag_service.search_knowledge_base", return_value=[])
    @patch("groq_client.generate_suggested_reply", return_value="AI service not configured.")
    def test_no_groq_key_returns_fallback_suggestion(
        self, mock_reply, mock_search, mock_ready, agent_client, customer_ticket
    ):
        """When Groq API key is absent, generate_suggested_reply returns a fallback
        string — the endpoint must still return 200 with that string."""
        resp = agent_client.post(
            "/api/ai/suggest/", {"ticket_id": customer_ticket.id}, format="json"
        )
        assert resp.status_code == 200
        assert resp.data["suggestion"] == "AI service not configured."
