# SupportAI — Operation Manual

> Complete guide for customers, agents, and administrators. Covers installation, all user workflows, AI assistance usage, knowledge base operations, and troubleshooting.

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Installation & First Run](#2-installation--first-run)
3. [Environment Configuration](#3-environment-configuration)
4. [User Roles & Access Control](#4-user-roles--access-control)
5. [Customer Guide](#5-customer-guide)
6. [Agent Guide](#6-agent-guide)
7. [Admin Guide](#7-admin-guide)
8. [AI Usage Guide](#8-ai-usage-guide)
9. [Knowledge Base Operations](#9-knowledge-base-operations)
10. [Ticket Lifecycle & State Machine](#10-ticket-lifecycle--state-machine)
11. [API Reference](#11-api-reference)
12. [Troubleshooting](#12-troubleshooting)

---

## 1. System Overview

SupportAI is a three-tier customer support platform backed by an AI pipeline:

```
┌──────────────────────────────────────────────────────────────┐
│                  BROWSER  (React + Vite)                      │
│  LandingPage · Dashboard · TicketDetail · KB · AdminPanel    │
└────────────────────────┬─────────────────────────────────────┘
                         │  HTTPS · JSON · JWT Bearer
┌────────────────────────▼─────────────────────────────────────┐
│             DJANGO REST FRAMEWORK  (port 8000)                │
│                                                               │
│   Auth Views   ·   Ticket Views   ·   AI Views   ·  KB Views │
│                                                               │
│          ┌────────────────┬──────────────────┐               │
│          ▼                ▼                  ▼               │
│      SQLite DB        Groq API          FAISS Index          │
│     (db.sqlite3)     (remote LLM)    (local vectors)         │
└──────────────────────────────────────────────────────────────┘
```

**Key design decisions:**
- All AI answers are **strictly grounded** in uploaded KB documents — the LLM cannot hallucinate outside them.
- JWT tokens expire after **15 minutes**; silent refresh extends sessions for up to **7 days** without re-login.
- The FAISS vector index is file-based — no external vector database is required.
- All role restrictions are enforced **server-side**; frontend restrictions are defence-in-depth only.

---

## 2. Installation & First Run

### Prerequisites

| Dependency | Version |
|---|---|
| Python | 3.11+ (3.13 tested) |
| Node.js | 18+ |
| pip | latest |
| npm | 9+ |

### Step 1 — Backend

Open a terminal and run:

```bash
cd ai-tech-support-platform/backend

# Create and activate Python virtual environment
python -m venv venv
source venv/bin/activate          # macOS/Linux
venv\Scripts\activate.bat         # Windows CMD
venv\Scripts\Activate.ps1         # Windows PowerShell

# Install all Python dependencies
pip install -r requirements.txt

# Create the environment file
cp .env.example .env
# Open .env and fill in:
#   DJANGO_SECRET_KEY=<50-char random string>
#   GROQ_API_KEY=<your key from console.groq.com>

# Apply database schema
python manage.py migrate

# (Optional) Load demo accounts and sample tickets
python manage.py seed

# Launch the development server
python manage.py runserver
```

Backend is available at **http://localhost:8000**

### Step 2 — Frontend

Open a second terminal:

```bash
cd ai-tech-support-platform/frontend

npm install

cp .env.example .env
# Verify VITE_BACKEND_URL=http://localhost:8000

npm run dev
```

Frontend is available at **http://localhost:5173**

### First-Time Admin Setup

If you did not run `seed`, create the first admin account manually:

```bash
# In backend/, venv active:
python manage.py createsuperuser
```

Then visit **http://localhost:8000/admin/**, log in, navigate to **Api > Users**, and set the user's **Role** to `admin`.

---

## 3. Environment Configuration

### `backend/.env` — Full Reference

```ini
# ── Django core ───────────────────────────────────────────────────
DJANGO_SECRET_KEY=replace-this-with-a-long-random-string
DEBUG=True                           # Set to False in production
ALLOWED_HOSTS=localhost,127.0.0.1    # Add your domain in production

# ── CORS ──────────────────────────────────────────────────────────
CORS_ORIGINS=http://localhost:5173,http://localhost:3000

# ── AI ────────────────────────────────────────────────────────────
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxx
```

**Production checklist:**
- `DEBUG=False`
- Strong, unique `DJANGO_SECRET_KEY`
- Add your domain to `ALLOWED_HOSTS` and `CORS_ORIGINS`
- Switch `DATABASES` in `config/settings.py` to PostgreSQL
- Run `python manage.py collectstatic` and serve with nginx

### `frontend/.env`

```ini
VITE_BACKEND_URL=http://localhost:8000
```

Set to your deployed backend URL in production (e.g. `https://api.yourdomain.com`).

---

## 4. User Roles & Access Control

Three roles with escalating permissions:

```
Customer  ⊂  Agent  ⊂  Admin
```

| Feature | Customer | Agent | Admin |
|---|:---:|:---:|:---:|
| Public RAG chat (no login) | ✓ | ✓ | ✓ |
| Register / Login | ✓ | ✓ | ✓ |
| Create support ticket | ✓ | — | — |
| View own tickets | ✓ | — | — |
| View assigned ticket queue | — | ✓ | ✓ |
| Update ticket status / priority | — | ✓ | ✓ |
| Get AI reply suggestion | — | ✓ | ✓ |
| View Knowledge Base | — | ✓ | ✓ |
| Upload KB documents | — | — | ✓ |
| Delete KB documents | — | — | ✓ |
| Rebuild KB index | — | — | ✓ |
| Analytics dashboard | — | — | ✓ |
| Manage users | — | — | ✓ |
| Create agent accounts | — | — | ✓ |

---

## 5. Customer Guide

### 5.1 Get an Instant Answer (No Login Required)

Visit **http://localhost:5173** — the landing page has a public AI chat widget.

```
1. Type your question in the "Ask your issue..." box
2. Click "Ask Now" or press Enter
3. The AI searches the knowledge base and returns a grounded answer
```

**What to expect:**
- If your question matches uploaded documents, you get a specific answer.
- If no relevant content exists in the KB, you get: *"Sorry, I can only answer questions related to our support knowledge base."*
- Greetings (hi, hello, thanks) get a friendly reply without a KB lookup.

---

### 5.2 Register an Account

```
Landing page → "Get Started" or "Create Ticket"
    └── Register page (/register)
          ├── Full Name
          ├── Email address
          ├── Password + Confirm Password
          └── Account Type: Customer
```

After registration you are automatically logged in and redirected to the dashboard.

---

### 5.3 Log In

```
Landing page → "Sign In" or /login
    ├── Enter Email + Password
    └── Click "Sign In"
          └── Redirects to /dashboard
```

Sessions last 7 days via silent JWT refresh — no re-login required within that window.

---

### 5.4 Create a Support Ticket

```
Dashboard → "New Ticket" button (top right)
    └── /tickets/new
          ├── Issue Title        (required, max 255 chars)
          ├── Description        (required, describe the problem in detail)
          └── Submit

On submission the AI automatically determines:
    ├── Priority: low / medium / high / critical
    ├── Category: bug / billing / infrastructure / account / general
    └── Criticality flag (for production outages)
```

You are redirected to the ticket detail page once it is created.

---

### 5.5 Track Your Tickets

```
Dashboard (/dashboard)
    └── Lists all tickets you created
          ├── Status and priority shown as colour-coded badges
          ├── Click any row to open the full ticket thread
          └── Search or filter by status/priority using the toolbar
```

### 5.6 Reply on a Ticket

```
Ticket Detail (/tickets/:id)
    └── Message thread shown in chronological order
          ├── Read agent replies
          ├── Type your message in the input box at the bottom
          └── Press Enter or click Send
                └── Message appears in the thread immediately
```

---

## 6. Agent Guide

Agents see everything customers can, plus their assigned ticket queue and AI tools.

### 6.1 View Your Ticket Queue

```
Dashboard (/dashboard)
    └── Shows all tickets assigned to you
          ├── Filter by Status, Priority, or keyword search
          └── Sorted by creation date (newest first)
```

### 6.2 Claim an Unassigned Ticket

Tickets with no assigned agent can be claimed:

```
Ticket Detail → Assign To dropdown → Select yourself → Save
    └── PATCH /api/tickets/:id/ { assignee_id: <your_id> }
```

You may only assign unassigned tickets to yourself (not to other agents).

### 6.3 Update a Ticket

In the right-hand panel of Ticket Detail:

```
Status dropdown       → Move to next valid state
Priority dropdown     → Adjust urgency level
Category dropdown     → Reclassify if needed
Assign To dropdown    → Reassign (admin only)
```

All changes auto-save when the dropdown selection changes.

**Valid status paths:**

```
open → in_progress → waiting → resolved → closed
                 ↑___________↓  (re-open from waiting)
resolved → open                (re-open from resolved)
any state → closed             (skip to archived)
```

### 6.4 Use the AI Reply Suggestion

The most powerful agent tool — AI generates a professional reply based on the ticket and your KB.

```
Ticket Detail
    └── Click the amber "AI" button (left of message input)
          └── Loading: "Generating suggestion..."
    └── Suggestion appears above the input box
          ├── Click "Use →" to paste it into the message box
          ├── Edit the suggestion as needed
          └── Click Send to deliver to the customer
```

The AI reads:
1. The ticket title and description
2. The last 5 messages in the conversation thread
3. The most relevant chunk(s) from the Knowledge Base

**Tip:** Always review AI suggestions before sending. The AI may miss nuance or require factual corrections specific to your customer's account.

### 6.5 Test the Knowledge Base

```
Knowledge Base (/kb)
    └── "Test RAG Search" panel (right side)
          ├── Enter a test query
          └── View matching chunks with relevance scores (0-100%)
```

Use this to verify that newly uploaded documents are retrievable before relying on them.

---

## 7. Admin Guide

### 7.1 Analytics Dashboard

```
Admin Panel (/admin) → Overview tab
    └── GET /api/admin/analytics/
          ├── KPI cards: total, open, resolved, critical tickets
          ├── Ticket breakdown by status (bar chart)
          ├── Ticket breakdown by priority (pie chart)
          ├── Ticket breakdown by category
          └── Agent performance table:
                ├── Assigned ticket count
                ├── Resolved ticket count
                └── Resolution rate (%)
```

### 7.2 Manage Users

```
Admin Panel → Users tab
    └── Full user list with role badges and status
          ├── Deactivate: disables login for the account
          ├── Activate: re-enables login
          └── Note: You cannot deactivate your own account
```

To **change a user's role** or **promote to admin**, use the Django admin panel:

```
http://localhost:8000/admin/
    └── Api > Users
          ├── Select the user
          ├── Change Role field
          └── Save
```

**Security note:** The API endpoint blocks promotion to `admin` role — this must be done via the Django admin or directly in the database.

### 7.3 Create Agent Accounts

```
Admin Panel → Agents tab → "Create Agent" button
    ├── Full Name
    ├── Email address
    └── Password
          └── Account is created with role="agent" (server-enforced)
```

New agent accounts are immediately active and eligible for auto-assignment.

### 7.4 Manage Agent Workload

```
Admin Panel → Agents tab
    └── Agent workload table
          ├── Unresolved ticket count per agent
          ├── Active / inactive status toggle
          └── Deactivated agents are excluded from auto-assignment
```

### 7.5 Knowledge Base Administration

```
Knowledge Base (/kb)
    ├── Upload Document → Admin only
    │       └── Supports: PDF, TXT, MD (max 10 MB)
    ├── Delete Document → Admin only
    └── Rebuild Index → Admin only
            └── POST /api/kb/rebuild/
                  └── Wipes and re-ingests all stored documents
                  └── Use when chunk parameters change or index is corrupted
```

---

## 8. AI Usage Guide

### 8.1 How the AI Suggestion System Works

When an agent clicks "AI" on a ticket, the following pipeline runs:

```
Step 1: FAISS Retrieval
    - Query = ticket title + description
    - Embed query → 384-dimensional vector (all-MiniLM-L6-v2)
    - Search FAISS index for nearest chunks (cosine-like via L2)
    - Return top matching KB chunk(s)

Step 2: Context Assembly
    - Combine retrieved KB chunks
    - Fetch last 5 messages from the ticket thread

Step 3: Groq LLM Generation
    - Model: llama-3.1-8b-instant (fast, cost-effective)
    - Prompt includes: ticket details + message history + KB context
    - Output: 2–4 sentence professional reply

Step 4: Display
    - Suggestion shown above the input box
    - Agent reviews, edits if needed, then sends
```

### 8.2 When to Use AI Suggestions

**Ideal use cases:**
- Repetitive questions covered in the KB (password reset, VPN setup, billing)
- Tickets where the customer needs step-by-step instructions
- High-volume periods when response time is critical
- Junior agents who need a starting point for complex tickets

**When to write manually:**
- Sensitive situations (account suspensions, billing disputes, escalations)
- Issues with no relevant KB content (new problems not yet documented)
- When you need to reference account-specific data the AI cannot see
- Emotionally difficult conversations requiring empathy beyond the template

### 8.3 AI Limitations

| Limitation | Details |
|---|---|
| KB-bound | AI can only use information from uploaded documents |
| No account data | AI does not have access to billing systems, CRM, or account records |
| Context window | Only last 5 messages are included in suggestion context |
| LLM hallucination | Even with RAG, the model may occasionally misstate details — always verify |
| Cold start | First request after server restart may take 3–5 seconds while the embedding model loads |

### 8.4 Public RAG Chat (Landing Page)

The public chatbot on the landing page uses the same RAG pipeline with an additional constraint: answers must come **entirely** from the KB. If the knowledge base is empty or has no relevant content, the chatbot says so explicitly rather than guessing.

**Rate limit:** 20 queries per minute per IP address.

### 8.5 Auto-Classification

Every ticket submitted by a customer is classified automatically:

| Field | Set by AI | Can be overridden by |
|---|---|---|
| Priority | Yes — Groq LLM | Agent (via dropdown) |
| Category | Yes — Groq LLM | Agent (via dropdown) |
| is_critical flag | Yes — Groq LLM | Cannot be changed via UI |

If Groq is unavailable, a rule-based fallback classifier runs instead (keyword matching on priority keywords).

---

## 9. Knowledge Base Operations

### 9.1 Supported File Types

| Format | Notes |
|---|---|
| PDF (`.pdf`) | Text extracted via pypdf; scanned images are not parsed |
| Plain text (`.txt`) | UTF-8 encoding preferred |
| Markdown (`.md`) | Treated as plain text; markdown syntax is indexed as-is |

**Maximum file size:** 10 MB per upload.

### 9.2 Uploading a Document

```
Knowledge Base (/kb) → "Upload Document" button
    └── Select a PDF, TXT, or MD file
          └── File is uploaded and indexed automatically
                ├── status: processing → ready (success)
                └── status: processing → error (extraction/embedding failed)
```

After upload, the document appears in the list with:
- Status badge (ready / processing / error)
- Chunk count and chunk size

### 9.3 Document Chunking

Large documents are split into overlapping chunks before indexing:

| Parameter | Value |
|---|---|
| Chunk size | 100 words |
| Overlap | 20 words |
| Minimum chunk | 10 words |

A 1000-word document produces approximately 12 chunks. More chunks = more precise retrieval, but also more FAISS index vectors.

### 9.4 Deleting a Document

```
Knowledge Base (/kb)
    └── Click the trash icon next to a document (admin only)
          └── Confirm the deletion prompt
                ├── Document record deleted from database
                ├── File deleted from media/kb_documents/
                └── Embeddings removed from FAISS index (index rebuilt in-memory)
```

### 9.5 Rebuilding the Index

Use **Rebuild Index** if:
- The FAISS index becomes inconsistent with the database
- You change chunking parameters and want to re-index all documents
- Documents show `ready` status but searches return no results

```
Knowledge Base (/kb) → "Rebuild Index" button (admin only)
    └── POST /api/kb/rebuild/
          └── Wipes current FAISS index
          └── Re-ingests every stored document from disk
          └── Returns: { rebuilt, errors, total_vectors, total_chunks }
```

---

## 10. Ticket Lifecycle & State Machine

### States

| State | Badge Color | Meaning |
|---|---|---|
| `open` | Blue | Created, waiting for agent to begin work |
| `in_progress` | Amber | Agent actively investigating/working |
| `waiting` | Purple | Blocked — awaiting customer info or third party |
| `resolved` | Green | Solution delivered, pending customer confirmation |
| `closed` | Gray | Archived — no further changes allowed |

### Valid Transitions

```
                  ┌─────────────────────────────┐
                  │                             ▼
open ──→ in_progress ──→ waiting ──→ resolved ──→ closed
  │            │              │
  │            │              └──→ in_progress  (re-open from waiting)
  │            │
  └────────────┴──────────────────────────────▶ closed  (skip to archived)

resolved ──→ open  (re-open from resolved)
```

**Server enforcement:** Attempting an invalid transition (e.g. `open → resolved`) returns HTTP 400 with a clear error message listing the allowed next states.

### Priority Levels

| Priority | Meaning | Auto-triggered by |
|---|---|---|
| `critical` | Production down, all users affected | "outage", "emergency", "production", "all users" |
| `high` | Major impact, cannot work, no workaround | "error", "crash", "broken", "cannot", "fail" |
| `medium` | Partial impact, workaround available | Default for most tickets |
| `low` | Cosmetic, informational, question | Minor or non-blocking issues |

---

## 11. API Reference

All authenticated endpoints require: `Authorization: Bearer <access_token>`

### Authentication Endpoints

| Method | Endpoint | Body | Auth | Response |
|---|---|---|---|---|
| POST | `/api/signup/` | `{ username, email, name, password }` | Public | `{ user, access, refresh }` |
| POST | `/api/login/` | `{ username, password }` | Public | `{ user, access, refresh }` |
| GET | `/api/me/` | — | User | User object |
| POST | `/api/logout/` | `{ refresh }` | User | 204 No Content |
| POST | `/api/token/refresh/` | `{ refresh }` | Public | `{ access, refresh }` |

### Tickets

| Method | Endpoint | Query Params | Body | Auth |
|---|---|---|---|---|
| GET | `/api/tickets/` | `status`, `priority`, `search` | — | User |
| POST | `/api/tickets/` | — | `{ title, description, category? }` | Customer |
| GET | `/api/tickets/:id/` | — | — | User |
| PATCH | `/api/tickets/:id/` | — | `{ status?, priority?, category?, assignee_id? }` | Agent+ |
| POST | `/api/tickets/:id/messages/` | — | `{ content }` | User |

### AI

| Method | Endpoint | Body | Auth |
|---|---|---|---|
| POST | `/api/chat/` | `{ query }` | Public |
| POST | `/api/ai/classify/` | `{ title, description }` | Agent+ |
| POST | `/api/ai/suggest/` | `{ ticket_id }` | Agent+ |
| POST | `/api/ai/search/` | `{ query }` | Agent+ |

### Knowledge Base

| Method | Endpoint | Auth |
|---|---|---|
| GET | `/api/kb/` | Agent+ |
| POST | `/api/kb/upload/` | Admin |
| GET | `/api/kb/stats/` | Agent+ |
| POST | `/api/kb/rebuild/` | Admin |
| DELETE | `/api/kb/:id/` | Admin |

### Admin

| Method | Endpoint | Auth |
|---|---|---|
| GET | `/api/admin/analytics/` | Admin |
| GET | `/api/admin/users/` | Admin |
| PATCH | `/api/admin/users/:id/` | Admin |
| POST | `/api/admin/create-agent/` | Admin |
| GET | `/api/admin/agents/` | Admin |
| PATCH | `/api/admin/agents/:id/` | Admin |

---

## 12. Troubleshooting

### Backend won't start

**`No module named 'django'`**
```bash
source venv/bin/activate     # or venv\Scripts\activate on Windows
pip install -r requirements.txt
```

**`ImproperlyConfigured` / missing secret key**
```bash
cp .env.example .env
# Edit .env and set DJANGO_SECRET_KEY
```

**Port 8000 already in use**
```bash
python manage.py runserver 8001
# Update frontend/.env: VITE_BACKEND_URL=http://localhost:8001
```

---

### Frontend won't start

**Blank page / 401 errors in browser console**
- Confirm backend is running on port 8000
- Confirm `frontend/.env` has `VITE_BACKEND_URL=http://localhost:8000`

**`npm: command not found`**
- Install Node.js 18+ from nodejs.org

---

### AI features not working

**Chat returns "AI assistant still starting up"**
- This is normal on first request — fastembed loads the ONNX model (~3 seconds)
- Send the request again after 5 seconds

**No results from KB search**
- At least one document must be uploaded and show status `ready`
- Use "Test RAG Search" on the KB page to confirm retrieval works

**Groq calls failing**
- Check `GROQ_API_KEY` in `backend/.env`
- Verify your Groq console quota has not been exhausted
- The system falls back to rule-based classification automatically

---

### Common HTTP Error Codes

| Code | Meaning | Resolution |
|---|---|---|
| 400 | Invalid input / bad status transition | Read the error message; check valid transitions in §10 |
| 401 | Expired or missing JWT | Log in again |
| 403 | Insufficient role | Action requires agent or admin role |
| 404 | Resource not found | Wrong ticket ID or you do not have access |
| 429 | Rate limit exceeded | Wait the period shown and retry |
| 500 | Server error | Check Django console for traceback |
| 503 | AI model not ready | Wait 5–10 seconds and retry |

---

### Database Reset

```bash
cd backend
rm db.sqlite3
python manage.py migrate
python manage.py seed       # optional: re-load demo data
```

### FAISS Index Reset

```bash
cd backend
rm -f faiss_index/index.faiss faiss_index/metadata.pkl
# Re-upload documents via the KB page — index rebuilds automatically
```
