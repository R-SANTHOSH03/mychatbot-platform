# PROJECT_CONTEXT.md — MYCHATBOT Multi-Tenant AI Chatbot SaaS

> **Read this file first, before starting any task.** It is the central map of the project so you do not need to scan the whole codebase.
> Last verified against the source: 2026-12-17 (product Phases 1–6 built). **No automated tests exist and the code has never been run end-to-end** (see §15, §18).
> If this document and the source code disagree, **the source code is the truth**: fix this document.

---

## 1. Project Overview

One platform, one backend, many companies (tenants). Each company registers, gets its own chatbots, uploads knowledge documents, and embeds a chat widget on its own website. Visitors chat; the backend retrieves **only that company's** knowledge (RAG), asks Google Gemini, and stores conversations and token usage. Company admins see conversations and analytics; the platform Super Admin sees all companies (counts only, never conversation content).

- Example tenants used in docs/UI copy: ABC Education, XYZ Travels, NORRIVANE. Do not use Real Estate examples.
- Product plan (7 phases): 1 Foundation, 2 Chatbot management, 3 Knowledge base, 4 AI chat engine, 5 JS widget, 6 Conversations & analytics → **built**; 7 Testing & deployment → **not started**.
- A separate, **unbuilt** billing/subscription plan exists as a prompt (plans Starter ₹499 / Growth ₹1,499 / Business ₹3,999, token cost tracking, usage limits, invoices). A strategy PDF was generated earlier but is no longer in the repo. No billing code exists.
- Tenant isolation rule: every company-owned row has `organization_id`; the tenant comes from the authenticated user's DB record (or the chatbot's DB row for the public widget), **never** from a client-supplied id.

## 2. Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI 0.115, SQLAlchemy 2.0 (psycopg 3), Pydantic v2, PyJWT, bcrypt (`backend/requirements.txt`) |
| Frontend | Next.js 15.1.3 (app router), React 19, TypeScript 5.7 (`frontend/package.json`), no UI/chart libs |
| Database | PostgreSQL on **Neon** (`main` branch). Schema + migrations owned by **Prisma 6** (`backend/prisma`); runtime access via SQLAlchemy |
| Vector DB | Qdrant (one shared collection, tenant-filtered) |
| AI | Google Gemini via `google-genai`: chat model (default `gemini-2.5-flash-lite`) and embedding model (default `gemini-embedding-001`, dim 768) |
| Documents | `pypdf` (PDF), `python-docx` (DOCX), plain text |
| Widget | `widget.js` (ES5 loader, Shadow DOM launcher) + iframe page `/embed/[publicId]` |
| Marketing site | Static HTML/CSS in `website/` (separate from the app) |
| Deploy/dev | `docker-compose.yml` (backend + Qdrant; DB is Neon), `backend/Dockerfile` (python:3.12-slim) |

## 3. Application Architecture

```
Browser (dashboard, Next.js :3000) ──JWT──▶ FastAPI :8000 ──▶ PostgreSQL (Neon)
Customer website ─ widget.js ─ iframe /embed/{publicId} ─public widget API + widget session token─▶ FastAPI
FastAPI ──▶ Qdrant (vectors, always filtered by organization_id + chatbot_id)
FastAPI ──▶ Gemini API (key only on the server)
```

- **Chat turn** (`services/chat_engine.run_chat_turn`, shared by dashboard Test chat and public widget): validate input → find/create conversation → save user message (commit) → retrieve tenant knowledge → build prompt → Gemini → classify reply (answered / unanswered / blocked / error) → save reply + update conversation counters → usage ledger rows.
- **Document pipeline** (`services/knowledge_processor.process_document`, FastAPI BackgroundTasks): read file → extract → chunk → embed → write `document_chunks` + Qdrant → mark `ready` or `failed`.
- **Two schema descriptions exist:** `backend/prisma/schema.prisma` (creates the tables) and `backend/app/models/*.py` (SQLAlchemy mapping). They must be kept in sync by hand (§7, §19).

## 4. Important Folder Structure

```
mychatbot-platform/
├─ README.md                      setup/run commands, phase table
├─ docker-compose.yml             qdrant + backend (env_file backend/.env)
├─ .env.example  .gitignore       (real .env files are git-ignored)
├─ docs/                          PROJECT_CONTEXT.md (THIS FILE)
├─ website/                       static marketing site (index.html, styles.css, global.css)
├─ backend/
│  ├─ Dockerfile  requirements.txt  package.json (Prisma scripts)  .env.example
│  ├─ prisma/schema.prisma        DB schema (source of migrations)
│  ├─ prisma/migrations/20261217000000_init/migration.sql  (+ migration_lock.toml)
│  └─ app/
│     ├─ main.py                  app, lifespan, CORS, routers, /api/health
│     ├─ core/                    config.py, database.py, security.py
│     ├─ api/deps.py              auth + tenant dependencies
│     ├─ api/routes/              admin, analytics, auth, chatbots, conversations, knowledge, organizations, playground, users, widget
│     ├─ models/                  SQLAlchemy models (base, organization, user, audit_log, chatbot, knowledge, conversation)
│     ├─ schemas/                 Pydantic: __init__ (org/user/auth/audit), chatbot, knowledge, chat
│     └─ services/                audit, slug, chatbot_ids, storage, extraction, chunking, embeddings, vector_store,
│                                 knowledge_processor, retrieval, gemini, llm, prompting, chat_engine
└─ frontend/
   ├─ lib/api.ts  lib/auth.tsx    API client, types, token store, auth context
   ├─ components/                 AppShell, ChatbotForm, DocStatus, RichText, WidgetPreview
   └─ app/                        layout, page (landing), login, register, forgot/reset-password,
                                  dashboard/*, admin/*, embed/[publicId], widget.js/route.ts, global.css, app.css
```

Not in git / generated: `backend/.venv`, `node_modules`, `.next`, `__pycache__`, `backend/data/` (uploads).

## 5. Frontend Architecture

- Next.js app router, all pages are `"use client"`. Auth state in `lib/auth.tsx` (`AuthProvider`, `useAuth`: user, organization, loading, login, register, logout, refresh). Token in `localStorage` key `mychatbot_token` (`tokenStore` in `lib/api.ts`, guarded by try/catch).
- `lib/api.ts`: `api<T>(path, options)` (JSON, Bearer token, throws `ApiError` with server `detail`), `apiUpload` (multipart), shared TS interfaces, `embedCode()`, `widgetScriptUrl()`, `formatBytes`, `formatCount`, `formatCompact`. `API_URL` = `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).
- `components/AppShell.tsx`: protected layout (redirects to `/login` if unauthenticated or role not in `allow`), sidebar from `NavItem[]`; `soon` flag renders a disabled item. Used by `dashboard/layout.tsx` (roles org_admin, org_member) and `admin/layout.tsx` (super_admin).
- **Colors:** only CSS variables from `app/global.css` (Ivory + Champagne theme). `app/app.css` must use variables, never hex values (chatbot brand colors come from each chatbot's own settings and are applied inline). Charts are plain HTML/CSS (no library).
- Whether the UI hides admin-only buttons from `org_member` users: **not verified** (the backend enforces it regardless).

### Frontend pages

| Route | File | Purpose | Main API calls |
|---|---|---|---|
| `/` | `app/page.tsx` | Landing | – |
| `/login`, `/register` | `app/login/page.tsx`, `app/register/page.tsx` | Auth | `/api/auth/login`, `/register` (via `useAuth`) |
| `/forgot-password`, `/reset-password` | `app/forgot-password/page.tsx`, `app/reset-password/page.tsx` | Password reset | `/api/auth/forgot-password`, `/reset-password` |
| `/dashboard` | `app/dashboard/page.tsx` | Overview: analytics (period + chatbot filters, 6 KPI tiles, `TrendChart` daily bars + table view, `QuestionList` popular/unanswered, usage per chatbot) + workspace stats + getting-started | `/api/analytics/*`, `/api/chatbots`, `/api/knowledge`, `/api/users`, `/api/conversations` |
| `/dashboard/chatbots` | `app/dashboard/chatbots/page.tsx` | Chatbot list, activate/deactivate | `/api/chatbots`, `/{id}/status` |
| `/dashboard/chatbots/new` | `.../new/page.tsx` | Create (uses `ChatbotForm`) | `POST /api/chatbots` |
| `/dashboard/chatbots/[id]` | `.../[id]/page.tsx` | Edit settings, widget preview, allowed domains, embed code | `/api/chatbots/{id}`, `/domains`, `/status` |
| `/dashboard/chatbots/[id]/playground` | `.../playground/page.tsx` | Test chat (conversation id kept in `sessionStorage`) | `/api/playground/*`, `/api/conversations/{id}/messages` |
| `/dashboard/knowledge` | `app/dashboard/knowledge/page.tsx` | Upload files / paste text, list, reprocess, delete, test search (`?chatbot=` preselects bot) | `/api/knowledge/*` |
| `/dashboard/knowledge/[id]` | `.../[id]/page.tsx` | Document detail + chunk browser | `/api/knowledge/{id}`, `/chunks` |
| `/dashboard/conversations` | `app/dashboard/conversations/page.tsx` | History: search (debounced), chatbot/channel/period filters, "has unanswered", load-more, message viewer | `/api/conversations`, `/{id}/messages`, `/api/chatbots` |
| `/dashboard/team` | `.../team/page.tsx` | Team CRUD | `/api/users` |
| `/dashboard/settings` | `.../settings/page.tsx` | Company profile + audit log | `/api/organizations/me`, `/me/audit-logs` |
| `/admin` | `app/admin/page.tsx` | Super Admin: platform stats, companies (activate/deactivate), AI usage by company | `/api/admin/*` |
| `/embed/[publicId]` | `app/embed/[publicId]/page.tsx` | Chat UI inside the widget iframe (talks only to `/api/widget/*`, token via postMessage) | `/api/widget/*` |
| `/widget.js` | `app/widget.js/route.ts` | Route handler serving the loader script (ES5, Shadow DOM launcher, iframe, `postMessage` handshake). Placeholders `__APP_URL__`, `__API_URL__` | `GET /api/widget/config/{id}` |

## 6. Backend Architecture

- `app/main.py`: `lifespan` runs `init_db()` (creates the Super Admin from `SUPERADMIN_*` if missing — **does not create tables**), `recover_interrupted_documents()`, `init_vector_store()`. CORS middleware for dashboard origins (`CORS_ORIGINS`) plus `widget_cors` middleware that allows any origin only for `/api/widget/*` (CORS is not the security control there). Version string `0.6.0 (Phase 6)`.
- Layering: **routes** (HTTP + permission + audit) → **services** (business logic, external calls) → **models** (SQLAlchemy). Schemas in `schemas/`.
- `core/database.py`: engine with `pool_pre_ping`, `pool_recycle=300`, `prepare_threshold=None` when the URL host contains `-pooler` (Neon PgBouncer). `SessionLocal(autoflush=False, expire_on_commit=False)`. `get_db()` dependency.
- `core/config.py`: `Settings` (pydantic-settings, reads `.env`), validator rewrites `postgresql://` to `postgresql+psycopg://`.
- Long work (document processing) uses FastAPI `BackgroundTasks` (lost on restart; interrupted docs are marked failed at startup).

## 7. Database Structure and Relationships

PostgreSQL (Neon). **Owner of the schema: `backend/prisma/schema.prisma`**; mirror in `backend/app/models/`. IDs are `varchar(36)` UUID strings generated in Python (`models/base.new_id`). Timestamps are `timestamptz`. Status/type columns are plain strings with constants in the model files (only `users.role` is a Postgres enum `user_role`).

| Table | Key columns | Relations (on delete) |
|---|---|---|
| `organizations` | name, slug (unique), industry, website, contact_email, is_active | parent of everything below |
| `users` | organization_id (NULL for super admin), email (unique), full_name, password_hash, role (`super_admin`/`org_admin`/`org_member`), is_active, last_login_at | org (CASCADE) |
| `password_reset_tokens` | user_id, token_hash (unique, sha256), expires_at, used_at | user (CASCADE) |
| `audit_logs` | organization_id?, user_id?, action, target_type, target_id, details (json), ip_address | org (SET NULL), user (SET NULL) |
| `chatbots` | organization_id, public_id (unique, used by widget), created_by, name, description, welcome_message, instructions, language, is_active, tone, response_length, temperature, fallback_message, strict_knowledge_only, max_history_messages, widget_title, brand_color, text_color, position, avatar_url, launcher_text, input_placeholder | org (CASCADE), creator user (SET NULL) |
| `chatbot_domains` | organization_id, chatbot_id, domain; unique (chatbot_id, domain) | org, chatbot (CASCADE) |
| `knowledge_documents` | organization_id, chatbot_id, uploaded_by, title, original_filename, file_type, file_size, storage_path, checksum_sha256, status (`pending/processing/ready/failed`), error_message, page_count, char_count, chunk_count, token_estimate, embedding_model, embedding_dim, processed_at; unique (chatbot_id, checksum_sha256) | org, chatbot (CASCADE), uploader (SET NULL) |
| `document_chunks` | organization_id, chatbot_id, document_id, chunk_index, page_number, content, char_count, token_estimate; `id` = Qdrant point id | org, chatbot, document (CASCADE) |
| `conversations` | organization_id, chatbot_id, channel (`widget`/`playground`), visitor_id, user_id, title (first question, ≤200), origin, page_url, user_agent, message_count, unanswered_count, total_tokens (chat only), last_message_at | org, chatbot (CASCADE), user (SET NULL) |
| `messages` | organization_id, chatbot_id, conversation_id, role (`user`/`assistant`), content, status (`answered/unanswered/blocked/error`, assistant only), sources (json), model, input/output/thinking/total_tokens, latency_ms, context_chunks, error_code, feedback (unused) | org, chatbot, conversation (CASCADE) |
| `usage_records` | organization_id, chatbot_id?, conversation_id?, usage_type (`chat`/`query_embedding`/`document_embedding`), model, input/output/thinking/total_tokens, estimated (bool), created_at; index (organization_id, created_at) | org (CASCADE), chatbot/conversation (SET NULL, ledger survives deletion) |

Qdrant: collection `QDRANT_COLLECTION` (default `knowledge_chunks`), cosine, size `EMBEDDING_DIM`; payload: organization_id (tenant index), chatbot_id, document_id, chunk_id, chunk_index, page_number, document_title, content.

Migrations: `backend/prisma/migrations/20261217000000_init` (all 11 tables) applied to Neon main. No billing tables exist.

## 8. API Endpoints Reference

Auth levels: **public**, **user** (any logged-in user), **company** (`get_tenant`: any company user), **admin** (`require_org_admin`), **super** (`require_super_admin`), **widget** (widget session token). Cross-tenant access returns 404.

| Method & path | Auth | Purpose | File |
|---|---|---|---|
| GET `/api/health` | public | DB + Qdrant status, config flags | `main.py` |
| POST `/api/auth/register` | public | Create organization + first admin, returns token | `routes/auth.py` |
| POST `/api/auth/login` · `/logout` · GET `/me` | public / user | Login, audit logout, current user+org | `routes/auth.py` |
| POST `/api/auth/forgot-password` · `/reset-password` | public | Reset flow (always same message; link only logged in development) | `routes/auth.py` |
| GET `/api/organizations/me` | company | Own org | `routes/organizations.py` |
| PUT `/api/organizations/me` · GET `/me/audit-logs` | admin | Update org, org audit log | `routes/organizations.py` |
| GET `/api/users` | company | Team list | `routes/users.py` |
| POST `/api/users` · PUT/DELETE `/api/users/{id}` | admin | Team CRUD (must keep ≥1 active admin; cannot delete self) | `routes/users.py` |
| GET `/api/chatbots` · `/{id}` · `/{id}/domains` | company | List/read | `routes/chatbots.py` |
| POST `/api/chatbots` · PUT `/{id}` · PATCH `/{id}/status` · DELETE `/{id}` | admin | Create/update/activate/delete (delete removes vectors + files first) | `routes/chatbots.py` |
| POST `/api/chatbots/{id}/domains` · DELETE `/{id}/domains/{domain_id}` | admin | Allowed websites (max 20, normalized) | `routes/chatbots.py` |
| GET `/api/knowledge/config` · `` (list, `?chatbot_id=`) · `/{id}` · `/{id}/chunks` | company | Read | `routes/knowledge.py` |
| POST `/api/knowledge/upload` · `/text` · `/{id}/reprocess` · DELETE `/{id}` | admin | Upload (PDF/DOCX/TXT/MD), paste text, reprocess, delete | `routes/knowledge.py` |
| POST `/api/knowledge/search` | company | Test retrieval (no min score) | `routes/knowledge.py` |
| GET `/api/playground/config` · POST `/chat` | company | Dashboard test chat (works for inactive bots) | `routes/playground.py` |
| GET `/api/conversations` | company | `{items,total}`; filters `chatbot_id, channel, unanswered_only, q, days, limit, offset` | `routes/conversations.py` |
| GET `/api/conversations/{id}` · `/{id}/messages` | company | Read | `routes/conversations.py` |
| GET `/api/analytics/overview` · `/conversations` · `/popular-questions` | company | KPIs, daily series, popular/unanswered questions (`days`, `chatbot_id`, `channel`, `unanswered_only`, `limit`) | `routes/analytics.py` |
| GET `/api/widget/config/{public_id}` · POST `/session` | public (Origin checked) | Widget config, issue session token | `routes/widget.py` |
| POST `/api/widget/chat` · GET `/messages` | widget | Visitor chat / restore own conversation | `routes/widget.py` |
| GET `/api/admin/stats` · `/usage` · `/organizations` · `/audit-logs`; PATCH `/organizations/{id}/status` | super | Platform stats, per-company usage (counts only), manage companies | `routes/admin.py` |

## 9. Authentication and Authorization

- Password hashing: bcrypt (`core/security.py`). Dashboard JWT (HS256, `JWT_SECRET_KEY`, expiry `ACCESS_TOKEN_EXPIRE_MINUTES`): claims `sub, org, role, iat, exp, jti`. **Identity only**: `deps.get_current_user` reloads the user from the DB and blocks disabled users and deactivated organizations.
- `deps.get_tenant` → `TenantContext(user, organization)`; use `ctx.organization_id` in **every** query. `require_org_admin`, `require_super_admin`.
- Roles: `super_admin` (no organization, only `/api/admin/*`), `org_admin` (all company writes), `org_member` (read-only on company data, may use Test chat).
- Logout is stateless (client discards token; event is audited).
- Password reset: random token, only its sha256 is stored, one-time, expiry `PASSWORD_RESET_EXPIRE_MINUTES`. Email sending is **not implemented** (link printed in dev log).
- **Widget security** (`routes/widget.py`): Origin/Referer host must match the chatbot's allowed domains (`*.example.com` wildcards, `www.` ignored); session token (`create_widget_token`, `aud=mychatbot-widget`, claims `bot, org, host, vid, url`) is bound to chatbot + org + website + visitor and **cannot** be used as a dashboard token; chatbot/org active status and domain are re-checked on every request; in-memory per-IP rate limits (`WIDGET_*`); visitors only see their own conversation; no tokens/model/errors/sources are returned to widget clients.

## 10. Feature Implementation Details

- **Chatbot management** (`routes/chatbots.py`, `services/chatbot_ids.py`, `schemas/chatbot.py`, `components/ChatbotForm.tsx`): CRUD, tone/length/language/temperature/instructions, strict-knowledge toggle, widget appearance, allowed domains, public id `<org-slug≤20>-<bot-name-slug≤20>-<6 hex>` (not secret).
- **Knowledge base** (`routes/knowledge.py`, `services/{storage,extraction,chunking,embeddings,vector_store,knowledge_processor,retrieval}.py`): upload validation (extension + real content, zip-bomb guard), checksum de-duplication per chatbot, background processing, status badges (`components/DocStatus.tsx`), chunk viewer, test search.
- **Chat engine** (`services/chat_engine.py`, `prompting.py`, `llm.py`, `gemini.py`): see §11.
- **Widget** (`app/widget.js/route.ts`, `app/embed/[publicId]/page.tsx`, `routes/widget.py`): launcher in Shadow DOM, iframe chat, visitor id in `localStorage`, session token, conversation restore.
- **Conversations** (`routes/conversations.py`, `dashboard/conversations/page.tsx`): list + search + filters + viewer.
- **Analytics** (`routes/analytics.py`, `dashboard/page.tsx`): per-company KPIs, daily series, popular and unanswered questions (grouped by normalized text; unanswered questions found with `lag()` over messages), per-chatbot usage.
- **Usage ledger** (`models/conversation.UsageRecord`, `services/llm.record_usage`): rows for chat (Gemini-reported tokens), query embeddings and document embeddings (**estimated**, chars/4, `estimated=true`). Written in a separate short DB session and never raises.
- **Super Admin** (`routes/admin.py`, `app/admin/page.tsx`): stats, company activate/deactivate, usage per company.
- **Audit log** (`services/audit.log_event`): actions seen in routes: `organization.registered/updated/activated/deactivated`, `user.login/logout/created/updated/deleted/password_reset`, `chatbot.created/updated/activated/deactivated/deleted/domain_added/domain_removed`, `knowledge.uploaded/reprocessed/deleted`.

## 11. Important Business Logic and Workflows

**Chat turn** (`chat_engine.run_chat_turn`): text trimmed, empty → 400, over `CHAT_MAX_MESSAGE_CHARS` → 400; existing conversation must match org + chatbot + channel (+ visitor for widget), else 404; max `CHAT_MAX_MESSAGES_PER_CONVERSATION`. User message is committed **before** the AI call. History = last `max_history_messages` non-error messages.
**Reply generation** (`_generate_reply`): no `GEMINI_API_KEY` → error reply (`ai_not_configured`). If the bot has any `ready` document → `retrieve()` (query = question, plus previous user question when the question is < 60 chars). Prompt order of authority: platform rules > company instructions > visitor message; knowledge is wrapped in `<knowledge>` tags and treated as data. Model answers `[[NO_ANSWER]]` when not in knowledge → status `unanswered`, `fallback_message` sent. Safety block → `blocked`; failures → `error` with friendly text. Max output tokens come from response length + thinking budget. Truncated answers get `…`.
**Counters:** `conversations.message_count += 2`, `unanswered_count`, `total_tokens` updated after each turn.
**Retrieval** (`retrieval.retrieve`): embed query → `vector_store.search` (mandatory org + chatbot filter, defence-in-depth payload check) → keep only chunks whose document still exists, belongs to the tenant/chatbot and is `ready`.
**Document processing:** `pending → processing → ready | failed`; chunks 1000 chars / 150 overlap; max `MAX_CHUNKS_PER_DOCUMENT`; re-processing replaces chunks and vectors; deletion removes vectors, file, then DB rows (cascade). `recover_interrupted_documents()` marks stuck documents failed at startup.
**Upload rules:** max `MAX_UPLOAD_MB`, max `MAX_DOCUMENTS_PER_CHATBOT`, allowed extensions pdf/docx/txt/md, duplicate content per chatbot → 409.
**Analytics windows:** `days` = calendar days in UTC including today; chatbot filter must belong to the caller's org (else 404).

## 12. Important File Reference

### Backend core
| File | Responsibility | Key items | Related |
|---|---|---|---|
| `backend/app/main.py` | App bootstrap, middleware, router registration, health | `init_db`, `init_vector_store`, `lifespan`, `widget_cors`, `health` | all routers |
| `backend/app/core/config.py` | All settings (env) | `Settings`, `settings`, `_use_psycopg3_driver`, `chat_thinking_budget`, `cors_origins_list` | every module |
| `backend/app/core/database.py` | Engine, session, `Base`, `get_db` | `engine`, `SessionLocal` | models, deps |
| `backend/app/core/security.py` | Passwords, JWTs, reset tokens, widget tokens | `hash_password`, `create_access_token`, `create_widget_token`, `decode_widget_token`, `generate_reset_token` | `deps.py`, `routes/auth.py`, `routes/widget.py` |
| `backend/app/api/deps.py` | Auth + tenant dependencies | `get_current_user`, `get_tenant`, `TenantContext`, `require_org_admin`, `require_super_admin` | every company route |

### Backend routes (`backend/app/api/routes/`)
| File | Feature | Notes |
|---|---|---|
| `auth.py` | Register/login/logout/me/reset | register creates org + admin |
| `organizations.py` | Own company profile + audit log | |
| `users.py` | Team CRUD | `_get_org_user`, `_admin_count` |
| `chatbots.py` | Chatbot CRUD, status, domains | `_get_org_chatbot`, `MAX_DOMAINS_PER_CHATBOT=20` |
| `knowledge.py` | Upload/text/list/chunks/reprocess/delete/search | `_create_document`, `_check_document_limit` |
| `playground.py` | Dashboard test chat | calls `run_chat_turn` (channel playground) |
| `conversations.py` | History list/filter/search + messages | `list_conversations` |
| `analytics.py` | Company analytics | `overview`, `daily_trend`, `popular_questions`, `_scope`, `_check_chatbot`, `_normalized` |
| `widget.py` | Public widget API | `RateLimiter`, `host_allowed`, `_load_public_chatbot`, `get_widget_session`, `widget_chat` |
| `admin.py` | Super Admin | `platform_stats`, `platform_usage`, `list_organizations`, `set_organization_status` |

### Backend services (`backend/app/services/`)
| File | Responsibility | Key functions |
|---|---|---|
| `chat_engine.py` | Chat turn orchestration (shared by playground + widget) | `run_chat_turn`, `_generate_reply`, `_load_history`, `_sources`, `ChatInputError` |
| `prompting.py` | Prompt/system instruction builders | `build_system_instruction`, `build_knowledge_block`, `build_retrieval_query`, `build_contents`, `max_output_tokens` |
| `llm.py` | Gemini generation + usage ledger writer | `generate`, `LLMResult`, `LLMError`, `record_usage` |
| `gemini.py` | Shared Gemini client | `get_gemini_client` |
| `embeddings.py` | Gemini embeddings (retry on 429/5xx) | `EmbeddingService.embed_documents/embed_query`, `estimate_tokens` |
| `retrieval.py` | Tenant-filtered search | `retrieve`, `RetrievedChunk` |
| `vector_store.py` | Qdrant wrapper (tenant filter mandatory) | `ensure_collection`, `upsert`, `search`, `delete` |
| `knowledge_processor.py` | Background document pipeline | `process_document`, `recover_interrupted_documents` |
| `extraction.py` | File validation + text extraction | `detect_file_type`, `extract_sections`, `ProcessingError` |
| `chunking.py` | Text chunking | `chunk_sections`, `chunk_text` |
| `storage.py` | Safe file storage under `UPLOAD_DIR` | `save_document`, `read_document`, `delete_document`, `delete_chatbot_files` |
| `audit.py` | Audit log writer | `log_event` |
| `slug.py`, `chatbot_ids.py` | Org slug / chatbot public id generation | `unique_org_slug`, `generate_public_id` |

### Models and schemas
| File | Contents |
|---|---|
| `backend/app/models/__init__.py` | Imports every model (registers tables); the import list used by routes |
| `models/base.py` | `IdMixin`, `TimestampMixin`, `utcnow`, `new_id` |
| `models/organization.py`, `user.py` (`UserRole`, `PasswordResetToken`), `audit_log.py`, `chatbot.py` (`Chatbot`, `ChatbotDomain`), `knowledge.py` (`KnowledgeDocument`, `DocumentChunk`, `DocumentStatus`), `conversation.py` (`Conversation`, `Message`, `ConversationChannel`, `MessageRole`, `MessageStatus`, `UsageRecord`, `UsageType`) | Table definitions + status constants |
| `schemas/__init__.py` | Org/user/auth/audit schemas |
| `schemas/chatbot.py` | Chatbot create/update/out, domain validation, `NULLABLE_FIELDS` |
| `schemas/knowledge.py` | Document, chunk page, search, config schemas |
| `schemas/chat.py` | Message/conversation/page, playground, widget schemas (widget schemas expose no internal fields) |

### Database
| File | Responsibility |
|---|---|
| `backend/prisma/schema.prisma` | Source of truth for the DB schema (uses `DIRECT_URL`) |
| `backend/prisma/migrations/20261217000000_init/migration.sql` | Initial migration (applied to Neon main) |
| `backend/package.json` | Scripts `db:migrate`, `db:migrate:dev`, `db:status`, `db:validate`, `db:studio` |

### Frontend
| File | Responsibility | Related |
|---|---|---|
| `frontend/lib/api.ts` | API client, types (incl. analytics types), helpers | every page |
| `frontend/lib/auth.tsx` | Auth context | `AppShell`, login/register pages |
| `frontend/components/AppShell.tsx` | Protected layout + sidebar | `dashboard/layout.tsx`, `admin/layout.tsx` |
| `frontend/components/ChatbotForm.tsx` | Chatbot settings form (tabs) | `chatbots/new`, `chatbots/[id]` |
| `frontend/components/WidgetPreview.tsx` | Live widget look preview | `chatbots/[id]` |
| `frontend/components/DocStatus.tsx` | Document status badge | knowledge pages |
| `frontend/components/RichText.tsx` | Safe rendering of AI text (no `dangerouslySetInnerHTML`) | playground, conversations, embed |
| `frontend/app/dashboard/page.tsx` | Overview + analytics (`TrendChart`, `QuestionList`, `niceScale`) | `routes/analytics.py` |
| `frontend/app/dashboard/conversations/page.tsx` | Conversation history UI | `routes/conversations.py` |
| `frontend/app/app.css`, `frontend/app/global.css` | Layout CSS / theme variables | all |
| `frontend/app/widget.js/route.ts`, `frontend/app/embed/[publicId]/page.tsx` | Widget loader + iframe UI | `routes/widget.py` |

### Other
| File | Responsibility |
|---|---|
| `docker-compose.yml` | qdrant + backend; backend uses `env_file: ./backend/.env`; `environment:` entries **override** env_file values (JWT_SECRET_KEY default, SUPERADMIN_*, GEMINI_API_KEY from root `.env`) |
| `backend/Dockerfile` | python:3.12-slim, installs requirements, runs uvicorn |
| `README.md` | Setup/run commands, phase table, per-phase notes |

## 13. Environment Variables (names only)

Backend (`backend/.env`; template `backend/.env.example`; settings in `core/config.py`): `ENVIRONMENT`, `DATABASE_URL`, `DIRECT_URL` (Prisma only), `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `PASSWORD_RESET_EXPIRE_MINUTES`, `CORS_ORIGINS`, `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD`, `GEMINI_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `EMBED_BATCH_SIZE`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `MAX_PDF_PAGES`, `MAX_DOCUMENTS_PER_CHATBOT`, `MAX_CHUNKS_PER_DOCUMENT`, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `RETRIEVAL_TOP_K`, `RETRIEVAL_MIN_SCORE`, `CHAT_MODEL`, `CHAT_THINKING_BUDGET`, `AI_TIMEOUT_SECONDS`, `CHAT_MAX_MESSAGE_CHARS`, `CHAT_MAX_CONTEXT_CHARS`, `CHAT_MAX_MESSAGES_PER_CONVERSATION`, `WIDGET_SESSION_TTL_MINUTES`, `WIDGET_RATE_LIMIT_PER_MINUTE`, `WIDGET_RATE_LIMIT_PER_HOUR`, `WIDGET_SESSIONS_PER_MINUTE`, `TRUST_PROXY_HEADERS`, `APP_NAME`.
Root `.env` (compose): `JWT_SECRET_KEY`, `GEMINI_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `CHAT_MODEL`, `CHAT_THINKING_BUDGET`.
Frontend (`frontend/.env.local`; template `frontend/.env.example`): `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_APP_URL`.
All `.env*` files are git-ignored except `*.example`. Never print or commit secret values.

## 14. Third-Party Integrations

- **Neon PostgreSQL** (pooled `-pooler` host for the API; direct host for Prisma migrations).
- **Google Gemini API** (`google-genai`): chat generation (`services/llm.py`) and embeddings (`services/embeddings.py`). Key is server-side only.
- **Qdrant** (`qdrant-client`): vector search with tenant filters.
- **Prisma 6** CLI (Node) for migrations only.
- No email provider, payment gateway, or analytics service is integrated.

## 15. Testing Structure and Commands

- **There are no automated tests** (no `tests/`, no pytest/jest config; verified).
- Manual checks: `GET /api/health`; FastAPI docs at `/docs`; `npm run db:status` in `backend/`; `npm run db:validate`.
- Planned (Phase 7): multi-company isolation tests, widget security and rate-limit tests, deployment.
- The user has asked for **fast delivery without running tests** during phases 1–6; confirm test scope before writing or running tests.

## 16. Completed Features

Phase 1 foundation/auth/orgs/users/audit · Phase 2 chatbot management + domains · Phase 3 knowledge base + Qdrant · Phase 4 chat engine + Test chat · Phase 5 widget (loader, iframe, domain validation, rate limits) · Phase 6 conversation history + search/filters, usage ledger, company analytics, Super Admin usage · Prisma migration to Neon (11 tables applied) . (Implemented in code; **runtime-untested**.)

## 17. Pending Features

- Phase 7: isolation/security tests, deployment hardening.
- Billing (strategy was discussed in chat; the PDF is no longer in the repo): plans, subscriptions, `model_pricing`, cost columns on `usage_records`, invoices, payments, wallet, limits/alerts, quota reservation, dashboards.
- Email delivery for password reset; message feedback (`messages.feedback` unused); website crawling; job queue for document processing; Redis-backed rate limiting.

## 18. Known Bugs and Limitations

- Nothing has been executed end-to-end; the first run may reveal Prisma-vs-SQLAlchemy mismatches (types, defaults, index names) — Prisma adds DB defaults that SQLAlchemy does not declare.
- Two sources of truth for the schema (Prisma + SQLAlchemy); no automated drift check.
- Rate limiter is in-memory per process (wrong with several instances).
- Background document processing is lost on restart (documents marked failed; user clicks Reprocess).
- Embedding token counts are estimates (chars/4); `AI_TIMEOUT_SECONDS` is applied as the Gemini client HTTP timeout (`services/gemini.py`).
- JWT is stateless (logout does not revoke), stored in `localStorage`; `postMessage` from the iframe uses target `"*"` (no secrets sent).
- `docker-compose.yml` `environment:` values override `backend/.env` for `JWT_SECRET_KEY` and `SUPERADMIN_*`.
- Analytics: per-chatbot and trend queries run several grouped queries per request; text search in conversations is an unindexed `ILIKE`-style scan (fine for MVP).
- Local Python found on the dev machine is 3.10; Docker image uses 3.12 — 3.10 compatibility was **not verified**.
- Unanswered-question detection assumes a reply's question is the message immediately before it in the same conversation.

## 19. Important Development Rules

1. **Tenant isolation first:** every query on company data filters by `ctx.organization_id` (from `get_tenant`); never accept `organization_id` from a request body/query. Missing/foreign ids return 404.
2. Vector operations must always pass `organization_id` (+ `chatbot_id`); do not add an unfiltered Qdrant search.
3. The Gemini API key never leaves the backend; never put secrets or internal fields (tokens, model, errors, sources) in widget responses (`Widget*` schemas).
4. Colors only via CSS variables from `global.css`; do not hardcode hex values in `app.css`/components (except per-chatbot brand colors).
5. **Schema changes:** edit `backend/prisma/schema.prisma` → `npm run db:migrate:dev -- --name <name>` (in `backend/`) → update the matching SQLAlchemy model in `backend/app/models/` and schemas → update §7 here. Do not use `create_all`.
6. Add code to existing files when reasonable; create new files only when truly needed (user preference). Keep replies short; the user prefers quick batches and does not want test runs unless asked.
7. Store tokens, never prices, in `usage_records`; costs are computed later from a versioned price table (billing plan).
8. Use `py` (not `python`) on the dev machine; commands are in `README.md`.
9. Never commit `.env` files or print secret values.

## 20. Future Development Guidelines (for AI coding agents)

- **Always read `docs/PROJECT_CONTEXT.md` before starting a new task.** Use §12 to find the relevant files; analyse only those, and read their dependencies only when necessary. Do not scan the whole project.
- Do not duplicate existing implementations: check §10 and §12 first (e.g. reuse `run_chat_turn`, `record_usage`, `get_tenant`, `api()` in `lib/api.ts`).
- Preserve existing architecture and business logic; do not modify unrelated modules.
- Verify actual code before assuming; a file's existence does not prove a feature works.
- **After every code change, update this document in the same task:**
  1. List the exact files you changed and update §12 (add new files, remove deleted ones).
  2. Update §8 if endpoints, parameters or permissions changed.
  3. Update §7 (and Prisma + SQLAlchemy) if the schema changed.
  4. Update §5/§10/§11 if UI or business logic changed.
  5. Move items between §16 Completed and §17 Pending; record new problems in §18.
  6. Remove outdated details; keep §13 names-only.
  7. If the document and the code conflict, the code wins: correct the document.
- Next planned work: Phase 7 (tests + deployment), then billing.
