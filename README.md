# MYCHATBOT — Multi-Tenant AI Chatbot SaaS Platform

One platform, one backend, many companies. Each company gets its own chatbots, knowledge and conversations, fully isolated by `organization_id`.

| Layer | Tech |
|---|---|
| Backend | Python + FastAPI (`backend/`) |
| Frontend | Next.js + React (`frontend/`) |
| Database | PostgreSQL on Neon (main branch) |
| Vector DB | Qdrant |
| AI | Gemini API |
| Marketing site | Static HTML (`website/`) |

## Setup & run (Windows PowerShell)

Run each block from the project folder: `mychatbot-platform`.

### 1. Install

```powershell
# Backend (Python 3.10+; use "py", not "python")
cd backend
py -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Database tools (Prisma) - same backend folder
npm install
cd ..

# Frontend
cd frontend
copy .env.example .env.local
npm install
cd ..
```

### 2. Settings (never committed: `.env` files are git-ignored)

In `backend/.env`:
- `DATABASE_URL` = Neon connection string (pooled host, with `-pooler`)
- `DIRECT_URL` = the same string with `-pooler` removed from the host (used by migrations)
- `GEMINI_API_KEY`, `JWT_SECRET_KEY`, `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD`

### 3. Database migration (Prisma, Neon)

```powershell
cd backend
npm run db:migrate                                  # apply migrations to Neon
npm run db:status                                   # check: "Database schema is up to date"

# After editing backend/prisma/schema.prisma:
npm run db:migrate:dev -- --name what_changed       # create + apply a new migration
```

After a table change, update the matching SQLAlchemy model in `backend/app/models`.

### 4. Run

```powershell
# Backend  ->  http://localhost:8000  (docs: /docs, health: /api/health)
cd backend
.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)  ->  http://localhost:3000
cd frontend
npm run dev
```

Qdrant (needed for knowledge upload and chat answers; requires Docker Desktop):

```powershell
docker run -p 6333:6333 qdrant/qdrant
```

### Alternative: backend + Qdrant with Docker

```powershell
copy .env.example .env        # set GEMINI_API_KEY in it
docker compose up --build
```

Default super admin (set `SUPERADMIN_EMAIL` / `SUPERADMIN_PASSWORD` in `backend/.env`):
`superadmin@mychatbot.local` / `ChangeMe123!`

In development, the password-reset link is printed in the backend logs.

## Theme

All colors live in `frontend/app/global.css` (and `website/global.css`). Change the variables there to re-theme everything.

## Build phases (from the project plan)

| Phase | Scope | Status |
|---|---|---|
| 1 | Project foundation: frontend + backend, PostgreSQL schema, auth, organizations, tenant isolation | ✅ Built |
| 2 | Chatbot management: CRUD, settings, unique chatbot IDs, activate/deactivate | ✅ Built |
| 3 | Knowledge base: upload, extract, chunk, embed, Qdrant, tenant-filtered retrieval | ✅ Built |
| 4 | AI chat engine: Gemini, RAG, instructions, conversations & messages | ✅ Built |
| 5 | JavaScript widget: `widget.js`, iframe UI, domain validation, embed script | ✅ Built |
| 6 | Conversations & analytics: history, filters, usage tracking, dashboard | ✅ Built |
| 7 | Testing & deployment: isolation tests, security, rate limits, Docker deploy | ⏳ Next |

### Phase 1 — what's included

**Backend**
- Tables: `organizations`, `users`, `password_reset_tokens`, `audit_logs`
- Roles: `super_admin` (platform), `org_admin`, `org_member` (company)
- JWT login, bcrypt password hashing, forgot/reset password (hashed one-time tokens)
- Tenant isolation: `get_tenant()` resolves the organization from the logged-in user's DB record. Client-supplied `organization_id` is never trusted. All user/org queries filter by it.
- Deactivated companies and disabled users are blocked.
- Audit log for registration, login, user and org changes.

**API**
- `POST /api/auth/register` · `login` · `logout` · `forgot-password` · `reset-password` · `GET /api/auth/me`
- `GET/PUT /api/organizations/me` · `GET /api/organizations/me/audit-logs`
- `GET/POST /api/users` · `PUT/DELETE /api/users/{id}` (company admin only for changes)
- `GET /api/admin/stats` · `GET /api/admin/organizations` · `PATCH /api/admin/organizations/{id}/status` · `GET /api/admin/audit-logs`
- `GET /api/health`

**Frontend**
- Landing, Login, Register company, Forgot / Reset password
- Company dashboard: Overview, Team (add/role/disable/delete), Company Settings + activity log
- Super Admin: company list with activate/deactivate, platform stats

### Phase 2 — what's included

**Backend**
- Tables: `chatbots`, `chatbot_domains` (both carry `organization_id`)
- Unique public chatbot ID, e.g. `abc-education-admissions-7f3a9c` (identifies the bot; not a secret)
- Settings: name, description, welcome message, AI instructions, language
- Response behavior: tone, response length, creativity (temperature), conversation memory, knowledge-only mode, fallback message
- Appearance: widget title, brand/text color, position, launcher text, placeholder, avatar
- Allowed website domains per chatbot (normalized, `*.example.com` wildcards, max 20) — enforced by the widget in Phase 5
- Every chatbot query is filtered by the caller's organization; another company's chatbot returns 404
- Company admins manage chatbots; members can view
- Audit log for create / update / activate / deactivate / delete / domain changes

**API**
- `GET/POST /api/chatbots` · `GET/PUT/DELETE /api/chatbots/{id}` · `PATCH /api/chatbots/{id}/status`
- `GET/POST /api/chatbots/{id}/domains` · `DELETE /api/chatbots/{id}/domains/{domain_id}`

**Frontend**
- Chatbots list (cards with ID, status, domain count, activate/deactivate)
- Chatbot builder with tabs (General / Response behavior / Appearance), Education / Travel / E-commerce instruction templates, and a live widget preview
- Chatbot detail: public ID, copyable embed code, allowed-domain manager, delete
- Overview and Super Admin pages now show chatbot counts

### Phase 3 — what's included

**How a document becomes searchable**

```
Upload (PDF / DOCX / TXT / pasted text)
  → validate type, size, real file content (not just the extension)
  → save file (path built from IDs, never from the file name)
  → background task: extract text (PDF keeps page numbers)
  → split into ~1000-character chunks with 150-character overlap
  → Gemini embeddings (RETRIEVAL_DOCUMENT)
  → Qdrant points with organization_id, chatbot_id, document_id, chunk_id
  → status = ready
```

**Backend**
- Tables: `knowledge_documents` (status, counts, checksum, embedding model) and `document_chunks` (chunk text; its ID is also the Qdrant point ID)
- Validation: PDF/DOCX/TXT only, max 10 MB, magic-byte checks, DOCX zip-bomb check, PDF page limit, encrypted/scanned PDF errors, duplicate-content detection per chatbot
- Statuses: queued → processing → ready / failed (with a clear error); failed or ready documents can be reprocessed
- Qdrant: one collection, `organization_id` indexed as the tenant key. Every search and delete filters by organization + chatbot; results are re-checked against the tenant before use
- Retrieval service (`app/services/retrieval.py`) is ready for the Phase 4 chat engine
- Deleting a document or chatbot also removes its vectors and files
- Embedding model and dimension are configurable (`EMBEDDING_MODEL`, `EMBEDDING_DIM`); never hardcoded. Changing them requires a new `QDRANT_COLLECTION` and reprocessing
- Gemini key is read from the server environment only

**API**
- `GET /api/knowledge/config`
- `POST /api/knowledge/upload` (multipart) · `POST /api/knowledge/text`
- `GET /api/knowledge?chatbot_id=` · `GET /api/knowledge/{id}` · `GET /api/knowledge/{id}/chunks`
- `POST /api/knowledge/{id}/reprocess` · `DELETE /api/knowledge/{id}`
- `POST /api/knowledge/search` (test retrieval)

**Frontend**
- Knowledge Base page: chatbot picker, drag-and-drop multi-file upload, paste-text FAQs, live status (auto-refresh while processing), reprocess / delete
- "Test knowledge search": ask a question and see the matching passages, page numbers and match scores
- Document page: stats and every extracted chunk
- Overview, chatbot page and Super Admin stats now include knowledge

### Phase 4 — what's included

**How a question becomes an answer** (`app/services/chat_engine.py`)

```
Visitor message
  → chatbot + organization resolved from the database (never from the client)
  → save the question
  → search ONLY this chatbot's knowledge in Qdrant (short follow-ups include the previous question)
  → build prompt: platform safety + knowledge rules > company instructions > visitor message
     (knowledge wrapped in <knowledge> tags and treated as data, not instructions)
  → Gemini (chat model, chatbot's temperature, length, tone, language, memory)
  → answered | unanswered (fallback message) | blocked (safety) | error (friendly message)
  → save the reply with model, input/output/thinking tokens, latency and sources used
```

**Backend**
- Tables: `conversations` and `messages` (both carry `organization_id` and `chatbot_id`)
- Every AI reply stores model version, input/output/thinking/total tokens and latency, ready for usage tracking and billing
- Strict knowledge mode: if the answer is not in the knowledge, the model returns a marker and the chatbot's fallback message is sent; the question is saved as **unanswered**
- Errors (AI down, rate limits, missing key, vector DB down) never crash the chat: a friendly message is sent and the error code is stored
- One shared Gemini client (timeout + one quick retry); `CHAT_MODEL` and `CHAT_THINKING_BUDGET` are settings, not code
- Limits: message length, knowledge characters per question, messages per conversation

**API**
- `GET /api/playground/config` · `POST /api/playground/chat`
- `GET /api/conversations` · `GET /api/conversations/{id}` · `GET /api/conversations/{id}/messages`

**Frontend**
- Test chat page for every chatbot (Chatbots → Test chat): brand colors, typing indicator, safe formatting of replies, status of each reply, knowledge used with page numbers and match scores, tokens and response time, conversation kept across page reloads
- Super Admin stats: conversations, AI replies, unanswered/failed replies and tokens used

### Phase 5 — what's included

**Add the chatbot to any website** (embed code is on each chatbot's page):

```html
<script src="http://localhost:3000/widget.js" data-chatbot-id="YOUR-CHATBOT-ID" defer></script>
```

```
Customer page loads widget.js (same file for every company)
  → GET  /api/widget/config/{id}   browser Origin must be an Allowed website → launcher button appears
  → visitor clicks → chat UI opens in an iframe (/embed/{id})
  → POST /api/widget/session        Origin checked again → signed 12-hour token
                                    (chatbot + organization + website + visitor; cannot be used as a dashboard login)
  → POST /api/widget/chat           token + rate limits → same chat engine as Test chat
  → GET  /api/widget/messages       restores the visitor's own conversation after a page change
```

- Launcher drawn in Shadow DOM (host site CSS cannot break it); chat UI isolated in an iframe; mobile = full screen
- Chatbot and organization must be active; deactivating a bot or removing a domain takes effect immediately
- Rate limits per visitor IP (`WIDGET_RATE_LIMIT_PER_MINUTE`, `WIDGET_RATE_LIMIT_PER_HOUR`, `WIDGET_SESSIONS_PER_MINUTE`); in-memory, so use Redis when running several backend instances
- Visitors only ever see their own conversation; no tokens, model names, errors or sources are sent to the browser
- Gemini key never leaves the backend

**Try it locally:** add `localhost` to the chatbot's Allowed websites, paste the embed code into any HTML page and serve it over http (for example `npx serve website`), not as a local file.

### Phase 6 — what's included

**Usage ledger** — new table `usage_records`: one row per AI call (chat reply, question embedding, document embedding) with organization, chatbot, conversation, model and token counts. Tokens only, never prices (rates change; billing will multiply tokens by the current rate). Written in its own short transaction, so tokens are recorded even if the reply later fails. Embedding counts are estimates (about 4 characters per token) and flagged `estimated`; chat counts come from Gemini.

**API** (all filtered by the logged-in user's organization; a chatbot id from another company returns 404)
- `GET /api/analytics/overview?days=30&chatbot_id=` — conversations (website vs test), questions, answer rate, unanswered / blocked / errors, average reply time, tokens by type, document counts, usage per chatbot
- `GET /api/analytics/conversations?days=&chatbot_id=` — daily series (every day present, zeros included)
- `GET /api/analytics/popular-questions?days=&chatbot_id=&channel=&unanswered_only=&limit=` — most asked questions, or the questions the chatbot could not answer (knowledge gaps); "How can I apply?" and "how can i apply" count as one
- `GET /api/conversations?q=&chatbot_id=&channel=&days=&unanswered_only=&limit=&offset=` — now returns `{ items, total }`; `q` searches the words of the conversation (visitor-typed `%` and `_` are matched literally)
- `GET /api/admin/usage?days=` — per-company counts and token usage (Super Admin; counts only, never conversation content)

**Frontend**
- **Overview**: period (7/30/90 days) and chatbot filters, six KPI tiles, daily bar chart (conversations / questions / unanswered / AI tokens, hover tooltip, peak label, **Table** view for exact values), most-asked and unanswered questions, usage per chatbot
- **Conversations**: search, chatbot / channel / period filters, "has unanswered", load-more paging, full message viewer with status, tokens, response time and knowledge sources per reply
- **Super Admin**: AI usage by company

> Usage is recorded from Phase 6 onward; earlier chats have messages but no ledger rows. Before billing goes live, replace the estimated embedding counts with exact counts (Gemini `count_tokens`).

> Processing runs as a FastAPI background task. Move it to a job queue (Celery / RQ / Arq) before production. Documents interrupted by a restart are marked failed and can be reprocessed.

> Tables and migrations are owned by Prisma (`backend/prisma`). The API queries them with SQLAlchemy, so keep `schema.prisma` and `app/models` in sync.
