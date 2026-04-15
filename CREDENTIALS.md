# SupportAI — Demo Credentials

> These accounts are seeded into the local SQLite database by `python manage.py seed`.
> The application runs at: **http://localhost:5173**

---

## Application Login Credentials

| Role | Email | Password | Access Level |
|---|---|---|---|
| **Admin** | admin@support.com | Admin@1234 | Full access: analytics, user management, KB upload/delete, all tickets, agent creation |
| **Agent** | agent@support.com | Agent@1234 | Ticket queue, AI reply suggestions, KB view/search |
| **Customer** | customer@support.com | Customer@1234 | Create tickets, RAG chat, view own tickets |

---

## Django Admin Panel

URL: **http://localhost:8000/admin/**

| Username | Password |
|---|---|
| admin | Admin@1234 |

Use the Django admin panel to:
- Promote a user to admin role (not possible via the app UI)
- Directly inspect or edit database records
- View JWT token blacklist entries

---

## Environment Variables (backend/.env)

> These are development-only values. **Replace all of them before any production deployment.**

| Variable | Development Value | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | See `backend/.env` | Must be a unique 50+ char random string in production |
| `GROQ_API_KEY` | See `backend/.env` | Obtain from [console.groq.com](https://console.groq.com) |
| `DEBUG` | `True` | Set `False` in production |
| `VITE_BACKEND_URL` | `http://localhost:8000` | Set to deployed API URL in production |

> **Security Warning:** Never commit real API keys to version control.
> The `backend/.env` file is listed in `.gitignore` and must never be pushed to a public repository.

---

## Token Lifetimes

| Token | Lifetime | Notes |
|---|---|---|
| Access token | 15 minutes | Sent with every API request |
| Refresh token | 7 days | Used to silently obtain a new access token |
| Refresh rotation | Enabled | Each refresh call issues a new refresh token and blacklists the old one |
