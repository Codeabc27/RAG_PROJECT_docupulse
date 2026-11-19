# DocuPulse — Project Technical Audit

**Audit Date:** November 19, 2026  
**Auditor Role:** Senior Software Architect & Engineering Lead  
**Repository:** `docupulse` (Python package `src/docupluse`, React frontend `frontend/`)  
**Audit Scope:** Full-stack source code, database schema, API design, security posture, testing, DevOps, and commercial product readiness (read-only audit; no source files modified).

---

## 1. Executive Summary & Project Overview

**DocuPulse** is an AI-powered Document Intelligence and Compliance Auditing web application. Users upload PDF, Markdown (`.md`), or plain text (`.txt`) documents through a React + Tailwind CSS single-page application. A FastAPI backend extracts and sanitizes the text, sends it to Google Gemini (`google-genai` SDK) to generate a structured compliance audit report (document type, executive summary, key obligations, risk flags with severity and verbatim quotes, and missing clauses), persists the document and report in SQLite via async SQLAlchemy, and supports grounded Q&A with citations against stored documents.

While the codebase demonstrates clean modern Python/FastAPI fundamentals (Pydantic v2 schemas, `SecretStr` for API keys, async SQLAlchemy, prompt-boundary escaping in `core/security.py`, and exponential-backoff retries in `services/llm.py`), it is currently an **early-stage MVP / prototype** rather than a commercially deliverable product. It lacks authentication and multi-tenancy, rate limiting, database migrations, containerization/CI, frontend tests, and production observability.

### Overall Scores
| Metric | Score | Summary |
| :--- | :---: | :--- |
| **Current Engineering Quality** | **5.4 / 10** | Clean modular basics and good Pydantic/async foundations, held back by missing migrations, HTTP-coupled services, unindexed/denormalized persistence, sparse test coverage, and zero DevOps/CI. |
| **Client Production Readiness** | **3.0 / 10** | Unauthenticated public endpoints directly expose paid Gemini quota and all stored documents; no rate limiting, no Docker/CI, no backups, no user management, and no export/confirmation UX. |

---

## 2. Technology Stack & Current Architecture

### Detected Stack
| Layer | Technology | Version / Spec |
| :--- | :--- | :--- |
| **Backend Runtime** | Python | `>=3.11` (`.python-version`: `3.13`) |
| **Web Framework** | FastAPI + Uvicorn | `fastapi>=0.115.0`, `uvicorn[standard]>=0.32.0` |
| **Validation & Config** | Pydantic v2 + `pydantic-settings` | `pydantic>=2.9.0`, `pydantic-settings>=2.6.0` |
| **AI / LLM SDK** | Google GenAI (`google-genai`) | `>=1.0.0` (configured: `gemini-2.5-flash` / `gemini-3.5-flash-lite`) |
| **Document Parsing** | `pypdf` | `>=5.0.0` (in-memory `BytesIO`) |
| **Database & ORM** | SQLAlchemy Async + `aiosqlite` | `sqlalchemy[asyncio]>=2.0.36`, `aiosqlite>=0.20.0` (SQLite `docupulse.db`) |
| **Frontend** | React + Vite + Tailwind CSS v4 | `react@^19.3.1`, `vite@^6.2.7`, `tailwindcss@^4.3.5` |
| **Backend Tooling** | `uv`, `pytest`, `pytest-asyncio`, `httpx`, `mypy`, `ruff` | Configured in `pyproject.toml` (not installed in audit container) |
| **Frontend Tooling** | ESLint | `eslint@^10.14.0` |

### Current Architecture Diagram

```mermaid
flowchart LR
    User["Browser (React 19 + Tailwind v4)"] -->|"/api/v1/* (Vite dev proxy -> :8000)"| API["FastAPI App (src/docupluse/main.py)"]
    API --> HealthRoute["GET /api/v1/health"]
    API --> DocRoutes["/api/v1/documents/* (routes/documents.py)"]
    DocRoutes --> Parser["services/parser.py (sync pypdf in async fn)"]
    Parser --> Security["core/security.py (tag escape + 100k truncate)"]
    DocRoutes --> LLM["services/llm.py (GeminiAuditService)"]
    LLM --> Gemini["Google Gemini API"]
    DocRoutes --> DB[("SQLite (docupulse.db) via AsyncSession")]
```

---

## 3. Category-Wise Technical Quality Assessment

| Category | Focus | Score (/10) | Key Justification |
| :--- | :--- | :---: | :--- |
| **Architecture** | Modularity, separation of concerns | **5.5** | Clean folder split (`api`, `core`, `models`, `schemas`, `services`), but route handlers directly execute SQLAlchemy queries and services raise `HTTPException`. |
| **Code Quality** | Readability, maintainability | **6.5** | Readable, well-typed Python and clean React components; marred by package typo `docupluse`, dead schema `DocumentSummaryItem`, and unused Vite template assets (`App.css`, SVGs). |
| **Backend** | API design, business logic | **6.0** | Good RESTful verbs, pagination, and Pydantic schemas; lacks repository layer, dependency health checks, async PDF offloading, and consistent error responses. |
| **Frontend** | Components, state, UX | **6.0** | Clean Tailwind UI and race-condition guard (`selectRequestRef`) in `App.jsx`; lacks delete confirmation, client-side size/drop validation, report export, and Q&A history. |
| **Database** | Schema, relationships, performance | **4.0** | Single `documents` table with `create_all()`, no Alembic migrations, no indexes on `created_at`, redundant JSON blob storage, and SQLite default. |
| **Security** | Authentication, vulnerabilities | **3.5** | Good prompt-boundary sanitization and `SecretStr`; **critical** absence of auth, RBAC, rate limiting, magic-byte file check, security headers, and `.env`/`.db` hygiene. |
| **Performance** | Bottlenecks, optimization | **4.5** | Sync `pypdf` blocks the async event loop; full file buffered in RAM; unindexed `ORDER BY created_at DESC`; frontend 60s timeout mismatches backend 184.5s retry window. |
| **Scalability** | Growth and system capacity | **3.5** | SQLite single-writer lock, in-process `@lru_cache` singletons, synchronous request-bound LLM calls (no background job queue), and no horizontal scaling path. |
| **Testing** | Unit, integration, E2E | **4.5** | 4 backend test files (542 lines) with deterministic mocks; zero frontend tests, no pagination/error/rollback/truncation tests, and no CI test runner. |
| **DevOps** | Docker, CI/CD, deployment | **1.0** | No `Dockerfile`, `docker-compose.yml`, `.dockerignore`, CI/CD pipeline, reverse proxy, or production static-file serving. |
| **Reliability** | Logging, error handling | **5.0** | Global 500 handler and Gemini retry/timeout logic exist; plain-text logging without request IDs, no DB rollback in `get_db_session`, and shallow `/health` check. |
| **Documentation** | Setup, API, maintenance | **2.0** | Root `README.md` is 0 bytes; no architecture/deployment docs; FastAPI OpenAPI docs are the only API reference. |
| **Product Quality** | Real-world usability | **4.0** | Core upload -> audit -> Q&A loop works cleanly, but lacks user accounts, exportable reports, search/filtering, truncation warnings, and delete confirmation. |

---

## 4. Verified Technical Findings & Security Risks

### Critical Severity
1. **Unauthenticated Access to Paid AI Quota & All Stored Documents**
   - **Affected Files:** `src/docupluse/api/routes/documents.py` (all routes: lines 68–210), `src/docupluse/models/document.py`
   - **Explanation:** None of the `/api/v1/documents/*` endpoints require authentication or tenant scoping. Any caller can upload documents (triggering billable Gemini API calls), list/read all documents, ask questions, or delete records.
   - **Business Impact:** Direct financial loss via API abuse and total confidentiality breach across clients.
   - **Recommended Solution:** Implement JWT/OAuth2 or API-key authentication, a `users` / `workspaces` table, `owner_id` foreign keys on `documents`, and authorization checks on every endpoint.

2. **No Rate Limiting or Abuse Protection**
   - **Affected Files:** `src/docupluse/api/routes/documents.py` (`POST /audit`, `POST /{document_id}/ask`), `src/docupluse/main.py`
   - **Explanation:** There is no per-IP or per-user rate limiting on expensive upload/LLM endpoints.
   - **Business Impact:** Vulnerable to denial-of-wallet attacks and service exhaustion.
   - **Recommended Solution:** Add rate limiting middleware (e.g., `slowapi` or Redis-backed token bucket) and per-tenant usage quotas.

### High Severity
3. **Synchronous CPU-Bound PDF Parsing Blocks Async Event Loop & Risks Memory/PDF Bombs**
   - **Affected Files:** `src/docupluse/services/parser.py` (lines 33–50, 72–94)
   - **Explanation:** `extract_and_sanitize_upload` is `async def`, yet calls synchronous `_extract_pdf_text` (`pypdf.PdfReader`) directly on the event loop thread. It also buffers the full upload in memory (`raw_bytes`) and only checks file extensions (`{".pdf", ".txt", ".md"}`), not magic bytes (`%PDF-`). A small compressed PDF can decompress into thousands of pages before `sanitize_document_text` truncates at `100_000` chars.
   - **Business Impact:** A single large/malformed PDF freezes all concurrent API requests and can OOM-crash the worker.
   - **Recommended Solution:** Offload PDF parsing via `asyncio.to_thread()` (or a worker pool), verify magic bytes + MIME type, enforce a max page limit and character-extraction early exit, and stream/temp-file large uploads.

4. **Silent Document Truncation at 100,000 Characters Without User Notice**
   - **Affected Files:** `src/docupluse/core/security.py` (lines 9, 19), `src/docupluse/services/parser.py` (line 55)
   - **Explanation:** `sanitize_document_text` silently slices `[:100_000]`. Large contracts lose their latter pages during both auditing and Q&A without any flag or UI warning.
   - **Business Impact:** Clients receive incomplete compliance audits ("No missing clauses" or missed risks) while believing the entire document was analyzed.
   - **Recommended Solution:** Track `is_truncated` and `original_char_count` in `IngestedDocument`, `DocumentRecord`, and API responses, surface a clear warning banner in `AuditReportView.jsx`, or implement chunked/map-reduce auditing.

5. **No Database Migrations (`Base.metadata.create_all`) & Unindexed Sorting**
   - **Affected Files:** `src/docupluse/core/database.py` (lines 41–45), `src/docupluse/models/document.py` (lines 10–30)
   - **Explanation:** Tables are auto-created on startup via `create_all`, with no Alembic migration history. `documents` has only a PK index on `id`, while `list_documents` orders by `(created_at DESC, id DESC)`.
   - **Business Impact:** Schema upgrades in production risk downtime or data loss; pagination degrades to full table scans as history grows.
   - **Recommended Solution:** Adopt Alembic migrations, add a composite index `ix_documents_created_at_id` on `(created_at, id)`, and support PostgreSQL (`asyncpg`) with explicit pool configuration.

6. **Frontend Timeout Mismatch with Backend Retry Window**
   - **Affected Files:** `frontend/src/api/client.js` (line 2: `DEFAULT_TIMEOUT_MS = 60_000`), `src/docupluse/services/llm.py` (lines 83, 141–191)
   - **Explanation:** Backend `GEMINI_TIMEOUT_SECONDS=60` with `max_retries=2` can take up to ~184.5s, whereas the frontend aborts at 60s.
   - **Business Impact:** Users see timeout errors on slow/retried audits even when the backend succeeds and writes the record to the database.
   - **Recommended Solution:** Move long-running audits to an async job pattern (`202 Accepted` + polling/SSE) or align timeouts and show retry/progress status.

### Medium Severity
7. **Package Naming Typo (`docupluse`), Root `main.py` with `reload=True`, and `.env`/`.db` in Archive**
   - **Affected Files:** `pyproject.toml` (line 6), `src/docupluse/**`, `main.py` (line 10), `.env`, `docupulse.db`, `.env.example` (line 4 vs `core/config.py` line 17)
   - **Explanation:** Package is named `docupluse` instead of `docupulse`; root `main.py` hardcodes `reload=True`; `.env` and `docupulse.db` were bundled in the project archive; `.env.example` specifies `gemini-3.5-flash-lite` while `config.py` defaults to `gemini-2.5-flash`.
   - **Business Impact:** Packaging/import confusion, accidental exposure of developer API keys/data, and environment drift.
   - **Recommended Solution:** Rename `docupluse` -> `docupulse`, remove `reload=True` from production entrypoints, rotate any exposed `GEMINI_API_KEY`, exclude `.env`/`*.db` from release archives, and align model defaults.

8. **Service Layer Coupled to FastAPI `HTTPException` & Global `lru_cache` Singletons**
   - **Affected Files:** `src/docupluse/services/llm.py`, `src/docupluse/services/parser.py`, `src/docupluse/api/routes/documents.py` (lines 34–65)
   - **Explanation:** Services raise `HTTPException` directly, and `_cached_audit_service` caches `GeminiAuditService` keyed by raw `api_key` string without closing the `genai.Client` on shutdown.
   - **Business Impact:** Prevents clean reuse in background workers/CLI and keeps raw secrets in cache keys.
   - **Recommended Solution:** Raise domain exceptions (`DocumentParseError`, `AIServiceError`) mapped in FastAPI exception handlers; manage `GeminiAuditService` on `app.state` in `lifespan`.

9. **Unverified AI Citations/Quotes & Shallow Health Check**
   - **Affected Files:** `src/docupluse/services/llm.py`, `src/docupluse/api/routes/health.py`
   - **Explanation:** `RiskFlag.quote` and `GroundedAnswer.citations` are not checked against `sanitized_text` for grounding; `/api/v1/health` does not check database connectivity.
   - **Business Impact:** Potential AI quote hallucinations appear authoritative in UI; load balancers route traffic to instances with broken DB connections.
   - **Recommended Solution:** Add fuzzy/normalized substring verification for quotes/citations and split `/health/live` vs `/health/ready` (checking `SELECT 1`).

10. **Destructive Delete Without Confirmation, Missing Client Validation & Dead Template Assets**
    - **Affected Files:** `frontend/src/components/HistoryList.jsx` (lines 104–116), `frontend/src/components/UploadPanel.jsx` (lines 26–33), `frontend/index.html` (line 7), `frontend/src/App.css`, `src/docupluse/schemas/audit.py` (`DocumentSummaryItem`)
    - **Explanation:** Clicking trash immediately deletes the document; drag-and-drop bypasses file extension/size validation; `<title>` is `frontend`; unused Vite assets remain; `DocumentSummaryItem` is unused.
    - **Business Impact:** Accidental data loss, wasted upload bandwidth, and unprofessional branding.
    - **Recommended Solution:** Add delete confirmation modal, validate file type/size in `UploadPanel.jsx`, update page title, and remove dead code/assets.

### Low Severity
11. **Inconsistent 404 Messages & Missing `session.rollback()` in `get_db_session`**
    - **Affected Files:** `src/docupluse/api/routes/documents.py` (lines 117–120, 143–146, 203–206), `src/docupluse/core/database.py` (lines 59–63)
    - **Explanation:** `get`/`ask` return `"Document not found."` while `delete` returns `f"Document '{document_id}' not found."`. `get_db_session` lacks explicit `except: await session.rollback()`.
12. **Empty `README.md` & Missing CORS / Security Headers Hardening**
    - **Affected Files:** `README.md`, `src/docupluse/main.py` (lines 46–52)
    - **Explanation:** `README.md` is 0 bytes; `CORSMiddleware` uses `allow_methods=["*"]`, `allow_headers=["*"]` with `allow_credentials=True`; no security response headers middleware.

---

## 5. Proposed Architecture Redesign

### Recommended Architecture: **Modular Monolith (Layered + Ports/Adapters)**
A microservices split is unjustified at this stage and would add network/operational overhead. A **Layered Modular Monolith** with explicit domain boundaries and protocol/interface ports for external AI and storage provides clean separation of concerns, testability, and a straightforward path to background workers if audit volume grows.

### Proposed Folder Structure
```text
docupulse/
├── alembic/                    # Database migrations
├── docs/                       # Audit, roadmap, architecture, API docs
├── docker/                     # Dockerfiles, nginx.conf, entrypoint scripts
├── src/docupulse/              # Fixed package name (was docupluse)
│   ├── main.py                 # App factory, middleware, lifespan, exception handlers
│   ├── core/
│   │   ├── config.py           # Validated settings (DB, CORS, Auth, AI, Limits)
│   │   ├── database.py         # Async engine, pool config, session dependency w/ rollback
│   │   ├── logging.py          # Structured JSON logging + request_id contextvar
│   │   ├── security.py         # Auth (JWT/API key), password hashing, prompt sanitization
│   │   └── exceptions.py       # Domain exceptions + HTTP exception mappers
│   ├── models/                 # SQLAlchemy ORM models (User, Document, AuditReport, QaMessage)
│   ├── repositories/           # Data access layer (DocumentRepository, UserRepository)
│   ├── schemas/                # Pydantic request/response DTOs
│   ├── services/
│   │   ├── parser.py           # Magic-byte validation + thread-offloaded PDF/text extraction
│   │   ├── llm.py              # GeminiClient adapter + citation verifier
│   │   └── document_service.py # Orchestrates ingest -> audit -> persist -> Q&A
│   └── api/
│       ├── dependencies.py     # Auth, pagination, service DI
│       └── routes/             # Thin HTTP controllers (health, auth, documents)
├── tests/                      # unit/, integration/, api/
└── frontend/
    └── src/
        ├── api/                # Typed/structured API client
        ├── components/         # UI components + confirmation modal + export
        ├── hooks/              # useDocuments, useAuth
        └── __tests__/          # Vitest + React Testing Library
```

### Proposed Architecture & Request Lifecycle Diagram

```mermaid
flowchart TB
    Client["Client Browser / API Consumer"] --> Proxy["Reverse Proxy (Nginx/Caddy + TLS + Security Headers)"]
    Proxy --> Static["Frontend Static Bundle (dist/)"]
    Proxy --> FastAPI["FastAPI Application"]
    subgraph FastAPI_App["DocuPulse Modular Monolith"]
        MW["RequestID + RateLimit + Auth + CORS Middleware"] --> Routes["API Routes (Thin Controllers)"]
        Routes --> DocSvc["DocumentService (Business Workflows)"]
        DocSvc --> Parser["ParserService (Threadpool + Magic Bytes)"]
        DocSvc --> LLMAdapter["GeminiAuditService (Protocol Port)"]
        DocSvc --> Repo["DocumentRepository"]
        Repo --> PG[("PostgreSQL / SQLite + Alembic")]
    end
    LLMAdapter --> Gemini["Google Gemini API"]
```

---

## 6. Reasons the Project Is Not Yet 10/10

1. **Zero Access Control:** No user accounts, authentication, or tenant isolation—anyone can read, delete, or exhaust Gemini API credits.
2. **Production Infrastructure Missing:** No Dockerfiles, Compose stack, Alembic migrations, CI/CD, HTTPS/reverse proxy, or backup strategy.
3. **Reliability & Scale Gaps:** Blocking `pypdf` on the async event loop, unindexed DB queries, silent 100k-char truncation, and mismatched frontend/backend timeouts.
4. **Incomplete Commercial UX:** No delete confirmation, no report export (PDF/Markdown), no Q&A history persistence, and no document search/filtering.
5. **Insufficient QA & Documentation:** Zero frontend tests, missing backend edge-case/rollback tests, and an empty `README.md`.
