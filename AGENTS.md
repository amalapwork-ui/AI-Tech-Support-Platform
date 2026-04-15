# Repository Guidelines

## Project Structure & Module Organization

Full-stack AI-powered customer support platform:

- **`backend/`** — Django + DRF app. Entry point: `python manage.py runserver`. `config/` holds settings, URLs, and WSGI. `api/` is the only Django app (models, serializers, views, urls, permissions). `groq_client.py` calls Groq LLM for ticket classification and reply suggestions. `rag_service.py` manages FAISS vector search over knowledge base documents using `sentence-transformers`.
- **`frontend/`** — React 19 + Vite SPA. `src/pages/` contains route-level views (LandingPage, LoginPage, RegisterPage, Dashboard, CreateTicket, TicketDetail, KnowledgeBase, AdminPanel). `src/components/ui/` holds 24+ Radix UI primitives. `src/hooks/useAuth.jsx` is the auth context. `src/services/api.js` holds all Axios API calls.

The `@` path alias maps to `frontend/src/` (configured in `vite.config.js`).

## Build, Test, and Development Commands

**Backend** (from `backend/` directory):
```bash
# On Windows, create/activate venv first: python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
# create .env — set DJANGO_SECRET_KEY and GROQ_API_KEY (see Environment Variables below)
python manage.py migrate
python manage.py seed           # populate demo users/tickets (skips if already seeded)
python manage.py seed --reset   # wipe seed data and re-seed
python manage.py runserver  # runs on port 8000
```

**Frontend** (from `frontend/` directory):
```bash
npm install
cp .env.example .env        # set VITE_BACKEND_URL=http://localhost:8000
npm run dev                 # dev server on port 5173
npm run build               # production build
npm run preview             # preview production build
```

> **Vite proxy:** In development, `VITE_BACKEND_URL` defaults to `""` (empty string) in `api.js`, and `vite.config.js` proxies `/api` and `/media` to `http://localhost:8000`. Leave `VITE_BACKEND_URL` unset (or empty) in `.env` for the proxy to work; only set it when targeting a remote backend.

Requires Node.js v18+ and Python 3.11+.

## Coding Style & Naming Conventions

**Frontend:**
- JavaScript only — no TypeScript. New page/component files use `.jsx`; existing `components/ui/` files use `.js` (Vite is configured to handle JSX in both).
- Tailwind CSS for all styling. Dark background uses literal hex (`#07070d`, `#0a0a0f`) rather than the `dark:` variant. Use `clsx` + `tailwind-merge` (`cn()` from `lib/utils.js`) for conditional classes.
- `eslint-plugin-react-hooks` is installed as a dev dependency; no flat ESLint config file is present in the repo, so rules are not currently enforced automatically.
- Forms use `react-hook-form` + `zod` for schema validation. Toast notifications use `sonner`. Charts use `recharts`.

**Backend:**
- Format with `black .` and `isort .` before committing. Type hints expected; `mypy` and `flake8` are available.
- Django ORM with SQLite (development). No MongoDB — all data is stored in `db.sqlite3`. FAISS index stored in `backend/faiss_index/`.
- JWT via `djangorestframework-simplejwt`. Custom permission classes `IsAgent` and `IsAdmin` are in `api/permissions.py`.

## API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/signup/` | public | Register |
| POST | `/api/login/` | public | Login → JWT |
| GET | `/api/me/` | user | Current user |
| POST | `/api/chat/` | public | RAG query |
| GET/POST | `/api/tickets/` | user | List / create tickets |
| GET/PATCH | `/api/tickets/:id/` | user | Get / update ticket |
| POST | `/api/tickets/:id/messages/` | user | Add message |
| GET/POST | `/api/kb/`, `/api/kb/upload/` | agent+ | KB documents |
| GET | `/api/kb/stats/` | agent+ | FAISS stats |
| POST | `/api/ai/suggest/` | user | AI reply suggestion |
| GET | `/api/admin/analytics/` | admin | Analytics |
| GET/PATCH | `/api/admin/users/:id/` | admin | User management |

## Environment Variables

| Variable | Service | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | backend | Must be changed in production |
| `GROQ_API_KEY` | backend | Required for AI features |
| `CORS_ORIGINS` | backend | Comma-separated allowed origins |
| `VITE_BACKEND_URL` | frontend | Points to Django (default: `http://localhost:8000`) |

## Testing Guidelines

Backend: run `pytest` from the `backend/` directory (installed via `requirements.txt`). If tests fail with missing `outstanding_token`/`blacklisted_token` tables, run `python manage.py migrate` first. Add tests under `backend/tests/`. Frontend: no test runner configured yet — add Vitest as a dev dependency when needed.
