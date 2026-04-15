# SupportAI — Agentic AI-Powered Tech Support Platform

> A production-grade customer support platform integrating a **Retrieval-Augmented Generation (RAG) pipeline**, **Groq LLM inference**, **FAISS vector search**, and a **full ticket management system** with role-based access control.
> Built with Django REST Framework + React (Vite) + Tailwind CSS.

---

## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [Solution Overview](#2-solution-overview)
3. [Feature Set](#3-feature-set)
4. [Tech Stack](#4-tech-stack)
5. [System Architecture](#5-system-architecture)
6. [Agentic AI Explanation](#6-agentic-ai-explanation)
7. [Ticket Lifecycle](#7-ticket-lifecycle)
8. [Installation](#8-installation)
9. [Environment Variables](#9-environment-variables)
10. [Project Structure](#10-project-structure)
11. [API Reference](#11-api-reference)
12. [Security Features](#12-security-features)
13. [Challenges & Solutions](#13-challenges--solutions)
14. [Future Improvements](#14-future-improvements)

---

## 1. Problem Statement

Traditional IT support systems suffer from three recurring problems:

| Problem | Impact |
|---|---|
| Agents spend time answering repetitive questions | High cost, slow response |
| Ticket priority is set manually and inconsistently | Critical issues missed, SLA breaches |
| Knowledge is siloed in documents agents never read | Poor answer quality |

Support teams need a system that automates triage, surfaces relevant knowledge instantly, and assists agents with AI-generated responses — without replacing the human in the loop.

---

## 2. Solution Overview

SupportAI solves these problems through three integrated AI capabilities:

1. **Auto-classification** — Every ticket is automatically classified by priority, category, and criticality using Groq LLM the moment it is submitted.
2. **RAG-powered chat** — Customers get instant, knowledge-grounded answers from a public chatbot without needing to open a ticket.
3. **Agent reply assistance** — Agents receive context-aware AI-generated reply suggestions that combine KB knowledge with ticket conversation history.

All three capabilities share the same underlying pipeline: **embedding → FAISS retrieval → Groq LLM → structured response**.

---

## 3. Feature Set

### Customer Portal
- Public RAG chatbot on landing page (no login required)
- Account registration and JWT-authenticated login
- Create support tickets with AI-assisted auto-classification
- Track ticket status, receive agent replies in real time
- Full message thread per ticket

### Agent Portal
- Ticket queue filtered to assigned tickets
- Status management with forward-only state machine enforcement
- One-click AI reply suggestion (RAG + conversation history)
- Knowledge Base upload, deletion, and search testing
- Priority and category reclassification

### Admin Portal
- Full analytics dashboard (ticket breakdowns by status, priority, category)
- Agent performance metrics (assigned, resolved, resolution rate)
- User management (activate/deactivate, role management)
- Agent creation and workload monitoring
- KB rebuild (re-index all documents from scratch)

### Platform-wide
- JWT authentication with silent token refresh
- Role-Based Access Control (RBAC) at every endpoint
- IP-based rate limiting (login, signup, chat, token refresh)
- Security headers (X-Frame-Options, X-Content-Type-Options, HSTS in production)
- MIME magic-byte validation on file uploads
- Mobile-responsive dark UI

---

## 4. Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Backend** | Django 4.2 + Django REST Framework | REST API, ORM, authentication |
| **Auth** | djangorestframework-simplejwt | JWT access + refresh tokens with rotation |
| **Frontend** | React 19 + Vite | SPA, component rendering |
| **Styling** | Tailwind CSS + Lucide React | Dark UI, responsive layout |
| **LLM** | Groq API (`llama-3.1-8b-instant`) | Classification, RAG responses, reply suggestions |
| **Embeddings** | fastembed + ONNX Runtime | `all-MiniLM-L6-v2`, 384-dim vectors, no PyTorch |
| **Vector Search** | FAISS (`IndexFlatL2`) | Nearest-neighbour retrieval over KB chunks |
| **PDF Parsing** | pypdf | Text extraction from PDF documents |
| **Database** | SQLite (dev) / PostgreSQL-ready | Relational data: users, tickets, messages, KB metadata |
| **Caching** | Django LocMemCache | IP-based rate limit counters |
| **CORS** | django-cors-headers | Frontend-backend cross-origin requests |
| **Testing** | pytest + pytest-django | 188 tests: RBAC, security, enforcement, pipeline |

---

## 5. System Architecture

### High-Level Data Flow

```
                         BROWSER (React + Vite)
                    ┌──────────────────────────────┐
                    │  LandingPage  (public chat)   │
                    │  Dashboard    (tickets)        │
                    │  TicketDetail (messages + AI)  │
                    │  AdminPanel   (analytics)      │
                    └──────────┬───────────────────┘
                               │  HTTPS · JSON · JWT Bearer
                               │
                    ┌──────────▼───────────────────┐
                    │     DJANGO REST FRAMEWORK      │
                    │          port 8000             │
                    │                                │
                    │  ┌─────────┐  ┌────────────┐  │
                    │  │  Auth   │  │  Tickets   │  │
                    │  │  Views  │  │  Views     │  │
                    │  └─────────┘  └────────────┘  │
                    │  ┌─────────┐  ┌────────────┐  │
                    │  │  AI     │  │  KB        │  │
                    │  │  Views  │  │  Views     │  │
                    │  └────┬────┘  └──────┬─────┘  │
                    └───────┼──────────────┼────────┘
                            │              │
             ┌──────────────┼──────────────┼──────────────┐
             │              │              │               │
    ┌────────▼──────┐  ┌────▼────────┐  ┌─▼────────────┐ │
    │  Groq LLM API │  │ rag_service │  │   SQLite     │ │
    │  (remote)     │  │ (local)     │  │   (local)    │ │
    │               │  │             │  └──────────────┘ │
    │ llama-3.1-8b  │  │ FAISS index │                   │
    │               │  │ fastembed   │                   │
    └───────────────┘  └─────────────┘                   │
```

### Request Pipeline (RAG Chat)

```
User Query
    │
    ├─ Greeting? ──→ Instant response (no KB lookup)
    │
    ├─ Model ready? ──→ No: HTTP 503 "starting up"
    │
    ├─ [RETRIEVAL] embed_text(query)
    │       └─ fastembed all-MiniLM-L6-v2 → 384-dim float32 vector
    │
    ├─ [SEARCH] FAISS IndexFlatL2.search(query_vector, k=1)
    │       └─ Returns chunk text + L2 distance scores
    │
    ├─ No results? ──→ "I can only answer from our KB"
    │
    ├─ [LLM] Groq llama-3.1-8b-instant
    │       └─ System prompt: answer ONLY from provided context
    │       └─ Returns grounded answer
    │
    └─ HTTP 200 { answer, sources }
```

---

## 6. Agentic AI Explanation

### What is Agentic AI?

An **agentic AI system** is one that does not just respond to a single prompt — it perceives its environment, retrieves relevant knowledge, reasons about context, and takes actions toward a goal. It behaves more like an intelligent assistant than a lookup table.

SupportAI implements agentic behaviour across three distinct pipelines. Together they form a system that **understands, retrieves, decides, and responds** — the four pillars of agency.

---

### How SupportAI Behaves as an Agent

#### Pillar 1: Query Understanding

When a ticket is submitted, the system does not simply store text. It calls `classify_ticket()` which sends the title and description to Groq with a structured prompt. The LLM reads the semantic intent of the message and returns:

```json
{
  "priority": "critical",
  "category": "infrastructure",
  "is_critical": true,
  "suggested_assignment": "tier1",
  "confidence": 0.95
}
```

This is **understanding**, not keyword matching. A ticket saying *"our entire team cannot log in since the update"* is correctly classified as `critical / account` even though it does not contain the word "critical".

The system also falls back to rule-based classification (`_fallback_classify`) if Groq is unavailable — a graceful degradation pattern that ensures the agent never completely fails.

---

#### Pillar 2: Context Retrieval

Before generating any response, the system retrieves relevant knowledge from the vector database. This retrieval step is what separates an agentic RAG system from a pure chatbot:

```
Query → embed (384-dim vector) → FAISS L2 search → top-k chunks
```

The embedding model (`all-MiniLM-L6-v2` via fastembed/ONNX) converts the query into a dense vector representation. FAISS finds the most semantically similar chunks from all uploaded documents by minimising L2 (Euclidean) distance in 384-dimensional space.

The key insight: **the agent doesn't know the answer in advance** — it finds it from structured knowledge at query time. This is fundamentally different from a fine-tuned model with baked-in answers.

---

#### Pillar 3: Decision Making

The system makes multiple decisions autonomously:

| Decision | Logic | Location |
|---|---|---|
| Is this a greeting? | String match against set | `ChatView` |
| Is the model ready? | Non-blocking `_model is not None` check | `rag_service.is_model_ready()` |
| Which agent gets this ticket? | Least-loaded active agent by unresolved count | `_auto_assign_agent()` |
| Is this a valid status transition? | `VALID_TRANSITIONS` state machine | `TicketUpdateSerializer` |
| Is the file actually a PDF? | Magic-byte header check `b"%PDF"` | `KBDocumentUploadView` |
| Should we use Groq or fallback? | Client availability check | `groq_client.get_client()` |

Auto-assignment in particular demonstrates genuine agent decision-making: the system queries all active agents, annotates each with their current unresolved ticket count, and selects the least-loaded one — minimising queue depth across the team without human input.

---

#### Pillar 4: Response Generation

The final LLM call does not just produce text — it produces **grounded, contextual, role-appropriate** text:

- **For public chat:** The prompt strictly instructs the model to answer only from provided KB context. If context is insufficient, the model is instructed to say so explicitly. This prevents hallucination.
- **For agent suggestions:** The prompt includes the ticket title, description, the last 5 messages of the conversation thread, and the retrieved KB chunks. The model generates a 2–4 sentence professional reply calibrated to the agent's audience (the customer).

```python
prompt = f"""You are an expert IT support agent. Generate a professional, helpful reply.

Ticket Title: {ticket_title}
Ticket Description: {ticket_description}

Conversation History:
{msg_history}

Relevant Knowledge Base Information:
{context}

Generate a professional, empathetic, and actionable reply. Be specific (2-4 sentences)."""
```

This is context-aware generation: the model's output changes depending on what was retrieved and what has already been said in the thread.

---

### Simple Chatbot vs. Agentic System — Key Differences

| Dimension | Simple Chatbot | SupportAI (Agentic) |
|---|---|---|
| Knowledge | Baked into model weights at training time | Retrieved live from uploaded KB documents |
| Response basis | Generates from memory, may hallucinate | Grounded strictly in retrieved context |
| Ticket handling | None | Auto-classifies priority, category, criticality |
| Assignment | Manual | Automatically routes to least-loaded agent |
| Context awareness | Single-turn | Uses full conversation history (last 5 messages) |
| Fallback behaviour | Hard failure | Rule-based fallback when LLM unavailable |
| Knowledge updates | Requires retraining | Upload a new document, indexed in seconds |
| State management | Stateless | Forward-only state machine enforces workflow |

---

### Agentic Decision Pipeline (End-to-End)

```
[CUSTOMER SUBMITS TICKET]
         │
         ▼
  classify_ticket(title, desc)
         │
  ┌──────▼──────────────────────────────────────────────────┐
  │  Groq understands:                                       │
  │  - What kind of problem is this? (category)             │
  │  - How urgent? (priority)                               │
  │  - Is this production-critical? (is_critical)           │
  └──────┬──────────────────────────────────────────────────┘
         │
  _auto_assign_agent()
         │
  ┌──────▼──────────────────────────────────────────────────┐
  │  System decides:                                         │
  │  - Query active agents by unresolved ticket count        │
  │  - Pick least-loaded → auto-assign                      │
  └──────┬──────────────────────────────────────────────────┘
         │
  Ticket created, agent notified

[AGENT REQUESTS AI SUGGESTION]
         │
         ▼
  search_knowledge_base(title + description, top_k=1)
         │
  ┌──────▼──────────────────────────────────────────────────┐
  │  RAG retrieves:                                          │
  │  - Embed query → 384-dim vector                         │
  │  - FAISS L2 search → closest KB chunks                  │
  │  - Return chunks + relevance scores                     │
  └──────┬──────────────────────────────────────────────────┘
         │
  generate_suggested_reply(title, desc, context, history)
         │
  ┌──────▼──────────────────────────────────────────────────┐
  │  Groq generates:                                         │
  │  - Reads ticket + last 5 messages + KB context          │
  │  - Produces grounded 2-4 sentence professional reply    │
  └──────┬──────────────────────────────────────────────────┘
         │
  Agent reviews → edits if needed → sends
```

---

## 7. Ticket Lifecycle

```
  ┌────────┐     ┌────────────┐     ┌─────────┐     ┌──────────┐     ┌────────┐
  │  open  │────▶│ in_progress│────▶│ waiting │────▶│ resolved │────▶│ closed │
  └────────┘     └────────────┘     └─────────┘     └──────────┘     └────────┘
      │                │                 │                │
      │                │                 └────────────────┘ (re-open to in_progress)
      │                │
      └────────────────┴────────────────────────────────────────────▶ closed
                                                    (can skip to closed from any state)
```

| State | Meaning |
|---|---|
| `open` | Created, awaiting agent pickup |
| `in_progress` | Agent actively working |
| `waiting` | Awaiting customer info or third-party action |
| `resolved` | Solution provided |
| `closed` | Archived, read-only |

Transitions are enforced server-side in `TicketUpdateSerializer.validate_status()`. Attempting an invalid transition returns HTTP 400. The frontend mirrors this logic to disable invalid options in the dropdown.

---

## 8. Installation

### Prerequisites

| Tool | Version |
|---|---|
| Python | 3.11+ |
| Node.js | 18+ |
| pip | latest (`python -m pip install --upgrade pip`) |

### Backend

```bash
cd ai-tech-support-platform/backend

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate.bat

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env: set DJANGO_SECRET_KEY and GROQ_API_KEY

# Apply database migrations
python manage.py migrate

# (Optional) Seed demo data
python manage.py seed

# Start server
python manage.py runserver
```

Backend: **http://localhost:8000**

### Frontend

```bash
cd ai-tech-support-platform/frontend

npm install
cp .env.example .env          # VITE_BACKEND_URL=http://localhost:8000
npm run dev
```

Frontend: **http://localhost:5173**

### First Admin Account

```bash
# Option A — Django superuser
python manage.py createsuperuser
# Then set role to "admin" in Django admin at /admin/

# Option B — Use the seed command (creates demo admin/agent/customer accounts)
python manage.py seed
```

### Running Tests

```bash
cd backend
pytest                          # 188 tests, ~4 min
pytest -v tests/test_security.py   # Security penetration tests only
pytest -v tests/test_rbac.py       # RBAC enforcement tests
```

---

## 9. Environment Variables

### `backend/.env`

| Variable | Required | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | Yes | Long random string (50+ chars). Change in production. |
| `DEBUG` | No | `True` for development, `False` for production |
| `ALLOWED_HOSTS` | No | Comma-separated: `localhost,127.0.0.1` |
| `CORS_ORIGINS` | No | Comma-separated: `http://localhost:5173` |
| `GROQ_API_KEY` | Yes | From [console.groq.com](https://console.groq.com) |

### `frontend/.env`

| Variable | Required | Description |
|---|---|---|
| `VITE_BACKEND_URL` | Yes | Backend base URL. Default: `http://localhost:8000` |

---

## 10. Project Structure

```
ai-tech-support-platform/
│
├── backend/
│   ├── manage.py                    # Django management entry point
│   ├── requirements.txt             # All Python dependencies
│   ├── .env.example                 # Environment variable template
│   ├── pytest.ini                   # Test configuration
│   │
│   ├── groq_client.py               # Groq LLM: classify, RAG response, reply suggest
│   ├── rag_service.py               # FAISS index, fastembed, chunking, ingestion
│   │
│   ├── config/
│   │   ├── settings.py              # Django settings (JWT, CORS, security, cache)
│   │   ├── urls.py                  # Root URL routing
│   │   └── wsgi.py                  # Production WSGI entry
│   │
│   ├── api/
│   │   ├── models.py                # User, Ticket, Message, KBDocument
│   │   ├── serializers.py           # DRF serializers + state machine + validation
│   │   ├── views.py                 # All API views + rate limiting + RBAC
│   │   ├── permissions.py           # IsAgent, IsAdmin permission classes
│   │   ├── urls.py                  # API URL patterns
│   │   ├── apps.py                  # App config (model pre-warm on startup)
│   │   ├── migrations/              # Database schema migrations
│   │   └── management/commands/
│   │       └── seed.py              # Demo data seeder
│   │
│   ├── tests/
│   │   ├── test_models.py           # ORM and model logic (40 tests)
│   │   ├── test_rbac.py             # Role-based access control (80 tests)
│   │   ├── test_security.py         # Penetration tests (29 tests)
│   │   ├── test_enforcement.py      # State machine + active-agent (19 tests)
│   │   └── test_pipeline.py         # AI/RAG pipeline (20 tests)
│   │
│   ├── faiss_index/                 # FAISS binary index + metadata (git-ignored)
│   └── media/kb_documents/          # Uploaded KB files (git-ignored)
│
├── frontend/
│   ├── index.html
│   ├── vite.config.js               # Vite config with /api proxy
│   ├── package.json
│   ├── tailwind.config.js
│   └── src/
│       ├── main.jsx                 # React entry point
│       ├── App.jsx                  # Router + PrivateRoute guards
│       │
│       ├── pages/
│       │   ├── LandingPage.jsx      # Public RAG chat
│       │   ├── LoginPage.jsx        # JWT login form
│       │   ├── RegisterPage.jsx     # Account creation
│       │   ├── Dashboard.jsx        # Ticket list (debounced search, filters)
│       │   ├── TicketDetail.jsx     # Message thread + AI suggestion panel
│       │   ├── CreateTicket.jsx     # Ticket submission form
│       │   ├── KnowledgeBase.jsx    # KB management + RAG search tester
│       │   └── AdminPanel.jsx       # Analytics + user/agent management
│       │
│       ├── components/
│       │   ├── Sidebar.jsx          # Navigation (mobile hamburger + overlay)
│       │   ├── StatusBadge.jsx      # Colour-coded status pill
│       │   ├── PriorityBadge.jsx    # Colour-coded priority indicator
│       │   └── ui/                  # Radix UI primitive components
│       │
│       ├── hooks/
│       │   └── useAuth.jsx          # Auth context: login/logout/register/me
│       │
│       └── services/
│           └── api.js               # Axios client + silent token refresh interceptor
│
├── .gitignore
├── README.md
├── OPERATION_MANUAL.md
├── CREDENTIALS.md
└── PROJECT_FULL_REPORT.txt
```

---

## 11. API Reference

All authenticated endpoints require: `Authorization: Bearer <access_token>`

### Authentication

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/signup/` | Public | Register; rate-limited: 3/10min per IP |
| POST | `/api/login/` | Public | Login → JWT; rate-limited: 5/5min per IP |
| GET | `/api/me/` | User | Current user profile |
| POST | `/api/logout/` | User | Blacklist refresh token |
| POST | `/api/token/refresh/` | Public | Rotate access token; rate-limited: 10/min per IP |

### Public Chat (RAG)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/chat/` | Public | RAG query; rate-limited: 20/min per IP |

### Tickets

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/api/tickets/` | User | List tickets (filtered by role) |
| POST | `/api/tickets/` | Customer | Create ticket + AI classify |
| GET | `/api/tickets/:id/` | User | Ticket detail + message thread |
| PATCH | `/api/tickets/:id/` | Agent+ | Update status/priority/assignee |
| POST | `/api/tickets/:id/messages/` | User | Add message (max 4000 chars) |

### AI

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/ai/classify/` | Agent+ | Classify ticket |
| POST | `/api/ai/suggest/` | Agent+ | Generate reply suggestion |
| POST | `/api/ai/search/` | Agent+ | Test RAG retrieval |

### Knowledge Base

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/api/kb/` | Agent+ | List KB documents |
| POST | `/api/kb/upload/` | Admin | Upload PDF/TXT/MD + ingest |
| GET | `/api/kb/stats/` | Agent+ | FAISS index statistics |
| POST | `/api/kb/rebuild/` | Admin | Rebuild entire index from disk |
| DELETE | `/api/kb/:id/` | Admin | Delete document + remove vectors |

### Admin

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/api/admin/analytics/` | Admin | Full platform analytics |
| GET | `/api/admin/users/` | Admin | All users |
| PATCH | `/api/admin/users/:id/` | Admin | Update role/is_active (not own account) |
| POST | `/api/admin/create-agent/` | Admin | Provision agent account |
| GET | `/api/admin/agents/` | Admin | Agents with workload counts |
| PATCH | `/api/admin/agents/:id/` | Admin | Update agent |

---

## 12. Security Features

| Feature | Implementation |
|---|---|
| JWT with rotation | 15-min access tokens; 7-day refresh tokens; `BLACKLIST_AFTER_ROTATION=True` |
| Silent token refresh | Axios interceptor with queue-drain for concurrent 401s; `_retry` guard prevents infinite loops |
| Role-Based Access Control | `IsAgent`, `IsAdmin` DRF permission classes on every endpoint |
| IDOR prevention | `_get_ticket()` checks `creator == user` (customer) and `assignee == user` (agent) |
| Rate limiting | IP-based via Django cache: login 5/5min, signup 3/10min, chat 20/min, refresh 10/min |
| Message length cap | 4000-char limit enforced server-side on all ticket messages |
| MIME magic-byte check | PDF uploads validated by reading first 4 bytes (`b"%PDF"`) |
| File type whitelist | Only `.pdf`, `.txt`, `.md` accepted |
| Upload size limit | 10 MB max enforced by Django settings |
| Admin self-lockout guard | Admin cannot modify their own account (backend 403 + frontend disabled button) |
| Role escalation prevention | Cannot promote to `admin` via any API endpoint |
| Active-agent enforcement | `is_active=True` filter on all agent queryset lookups |
| Security headers | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` |
| Production HSTS | `SECURE_HSTS_SECONDS=31536000` with `includeSubDomains` and `preload` |
| Production HTTPS | `SECURE_SSL_REDIRECT=True` when `DEBUG=False` |

---

## 13. Challenges & Solutions

### Challenge 1: 20+ Minute Startup Delay

**Problem:** The initial implementation used `sentence-transformers` (PyTorch backend). On Windows, Python 3.13 triggered Windows Defender scanning `torch_cpu.dll` (253 MB) on every process start, causing a 20–26 minute delay before the first API request could be served.

**Solutions explored:**

| Approach | Outcome |
|---|---|
| A: Add Defender exclusion for the venv | Works locally, not portable, not reproducible |
| B: Async pre-warming with ThreadPoolExecutor | Hid the delay but did not eliminate it |
| C: Replace PyTorch with fastembed (ONNX Runtime) | **Chosen — cold start: 2.36 seconds** |

**Final fix:** Replaced `sentence-transformers` with `fastembed 0.8.0`, which uses ONNX Runtime instead of PyTorch. No `torch_cpu.dll` is ever loaded. The `all-MiniLM-L6-v2` model produces identical 384-dimensional embeddings. Cold-start time dropped from 20+ minutes to under 3 seconds.

---

### Challenge 2: N+1 Query Performance in Analytics

**Problem:** `AdminAnalyticsView` iterated over every agent and ran two separate `.count()` queries per agent — O(2N) database queries.

**Fix:** Single annotated queryset using Django ORM `annotate()` with `Count()` and `Q()` filters — reduces to 1 query regardless of agent count.

---

### Challenge 3: Stale Test Patching Removed Code

**Problem:** A test in `test_rbac.py` patched `concurrent.futures.Future.result` to simulate a timeout, but the `AISuggestView` pipeline had been rewritten to be fully synchronous (no `ThreadPoolExecutor`). The mock had zero effect — the test always passed when it should have failed.

**Fix:** Replaced the mock target with `groq_client.generate_suggested_reply` raising `TimeoutError` directly. Updated expected status from 504 → 500 to match the synchronous exception handler.

---

### Challenge 4: Token Refresh Infinite Loop

**Problem:** The Axios response interceptor attempted a token refresh on 401 responses and replayed the original request. If the replayed request also returned 401, the interceptor would trigger another refresh — creating an infinite loop.

**Fix:** Added a `_retry` flag to the original request config. After one replay, any subsequent 401 forces logout instead of re-entering the refresh cycle.

---

## 14. Future Improvements

### AI Enhancements
- **Streaming responses** — Use Groq's streaming API to show token-by-token output in the chat UI
- **Multi-document retrieval** — Increase `top_k` and implement re-ranking (cross-encoder) for higher-quality context selection
- **Feedback loop** — Allow agents to rate AI suggestions; use ratings to filter low-quality chunks from the index
- **Automatic KB Q&A generation** — Generate FAQs from uploaded documents to seed a public FAQ page

### Architecture
- **PostgreSQL migration** — Replace SQLite with PostgreSQL for production; add connection pooling (pgBouncer)
- **Redis for rate limiting** — Replace LocMemCache with Redis so rate limit counters are shared across multiple Django workers
- **WebSocket notifications** — Replace polling with Django Channels for real-time ticket updates
- **Celery task queue** — Move document ingestion to an async Celery worker to unblock the upload response

### Security
- **Audit log** — Append-only log of all status changes, role changes, and KB operations
- **2FA for admin accounts** — TOTP-based second factor for administrator login
- **OAuth2 integration** — Allow login via Google / Microsoft Entra for enterprise customers
- **Dedicated secrets manager** — AWS Secrets Manager or HashiCorp Vault instead of `.env` files

### Scale
- **Horizontal scaling** — Containerise with Docker; deploy behind nginx with multiple Gunicorn workers
- **FAISS-GPU** — Move FAISS index to GPU for sub-millisecond retrieval at large document scale
- **Pinecone / Qdrant** — Replace file-based FAISS with a managed vector database for multi-instance deployments
