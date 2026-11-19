# DocuPulse — Advanced RAG & Production Implementation Roadmap

**Target:** Transform DocuPulse from an MVP prototype into a secure, tested, containerized, client-ready **Advanced RAG** commercial product.  
**Execution Rule:** Work on **one task at a time** in priority order, inspect affected files before editing, run tests after every change, and never mark incomplete work complete.

---

## Phase 1: Critical Bugs & Security

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **SEC-01** | **Clean leaked `.env`/`.db` artifacts & align model defaults** | Critical | `.env.example`, `src/docupluse/core/config.py`, `.gitignore` | None | Low |
| **SEC-02** | **Implement Authentication & Tenant Isolation (JWT + User/Document ownership)** | Critical | `models/`, `core/security.py`, `api/routes/auth.py`, `api/routes/documents.py`, `frontend/` | DB-01 | High |
| **SEC-03** | **Add Rate Limiting & Per-User/IP Quotas on AI Endpoints** | Critical | `main.py`, `api/routes/documents.py`, `core/config.py` | SEC-02 | Medium |
| **SEC-04** | **Harden File Upload Validation (Magic Bytes, Max Pages, Decompression Guard)** | High | `services/parser.py`, `core/exceptions.py` | None | Medium |
| **SEC-05** | **Harden CORS & Add Security Response Headers Middleware** | High | `main.py`, `core/config.py` | None | Low |
| **SEC-06** | **Surface Truncation Warnings & Verify AI Quote/Citation Grounding** | High | `core/security.py`, `services/parser.py`, `services/llm.py`, `schemas/audit.py`, `frontend/` | None | Medium |

### Acceptance Criteria & Testing (Phase 1)
- **SEC-01:** `.env.example` and `config.py` use the same default model; `.env` and `*.db` excluded from release packaging.
- **SEC-02:** Unauthenticated requests to `/api/v1/documents/*` return `401`; User A cannot read, ask, or delete User B's documents (`403`/`404`). Auth integration tests pass.
- **SEC-03:** Exceeding configured request rate returns `429 Too Many Requests` with `Retry-After` header.
- **SEC-04:** Spoofed `.pdf` (non-`%PDF-` header) returns `400`/`415`; oversized/decompression-bomb PDFs abort cleanly without OOM.
- **SEC-05:** Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`.
- **SEC-06:** Ungrounded quotes are flagged or filtered; full-document coverage is tracked cleanly.

---

## Phase 2: Architecture & Project Structure

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **ARC-01** | **Fix package typo `docupluse` -> `docupulse` & clean root `main.py`** | High | `pyproject.toml`, `src/docupluse/**`, `main.py`, `tests/**` | None | Medium |
| **ARC-02** | **Introduce Domain Exceptions & Remove `HTTPException` from Services** | High | `core/exceptions.py`, `main.py`, `services/llm.py`, `services/parser.py` | ARC-01 | Medium |
| **ARC-03** | **Introduce Repository & DocumentService Layers** | High | `repositories/document_repo.py`, `services/document_service.py`, `api/routes/documents.py` | ARC-01, ARC-02 | Medium |
| **ARC-04** | **Manage `GeminiAuditService` Lifecycle in `app.state` (Remove `lru_cache` secret key)** | Medium | `main.py`, `api/dependencies.py`, `api/routes/documents.py`, `services/llm.py` | ARC-02 | Low |
| **ARC-05** | **Remove Dead Code (`DocumentSummaryItem`, Vite template CSS/SVGs)** | Low | `schemas/audit.py`, `frontend/src/App.css`, `frontend/src/assets/`, `frontend/public/icons.svg` | None | Low |

---

## Phase 3: Database & APIs

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **DB-01** | **Set Up Alembic Migrations & Initial Schema Migration** | Critical | `alembic/`, `alembic.ini`, `core/database.py`, `pyproject.toml` | ARC-01 | Medium |
| **DB-02** | **Normalize Schema, Add Indexes `(created_at, id)` & Persist Q&A History** | High | `models/document.py`, `models/qa.py`, `alembic/versions/`, `schemas/audit.py` | DB-01 | Medium |
| **DB-03** | **Add PostgreSQL (`asyncpg`) + `pgvector` Support & `session.rollback()`** | High | `core/database.py`, `core/config.py`, `pyproject.toml` | DB-01 | Medium |
| **API-01** | **Standardize Error Payloads, 404 Messages & Add Readiness Health Check** | Medium | `api/routes/health.py`, `api/routes/documents.py`, `core/exceptions.py` | ARC-02 | Low |
| **API-02** | **Add Document Search/Filter Query Params & Export Endpoint (Markdown/JSON)** | Medium | `api/routes/documents.py`, `repositories/document_repo.py`, `schemas/audit.py` | DB-02 | Medium |

---

## Phase 4: Advanced RAG Pipeline (Core AI Upgrade)

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **RAG-01** | **Build Page- & Section-Aware Chunking Service (Replace 100k Truncation)** | High | `services/chunker.py`, `services/parser.py`, `schemas/document.py` | ARC-02 | Medium |
| **RAG-02** | **Create `document_chunks` Model (`pgvector` HNSW + Postgres `tsvector` GIN)** | High | `models/chunk.py`, `alembic/versions/`, `repositories/chunk_repo.py` | DB-03, RAG-01 | Medium |
| **RAG-03** | **Implement Batch Embedding Service (`EmbeddingProvider` Port + Gemini Embeddings)** | High | `services/embeddings.py`, `core/config.py` | ARC-04, RAG-01 | Medium |
| **RAG-04** | **Build Hybrid Retrieval (Vector + BM25/FTS via Reciprocal Rank Fusion)** | High | `services/retrieval.py`, `repositories/chunk_repo.py` | RAG-02, RAG-03 | High |
| **RAG-05** | **Add Query Rewriting, Reranking & Neighbor-Chunk Context Expansion** | Medium | `services/retrieval.py`, `services/llm.py` | RAG-04 | Medium |
| **RAG-06** | **Implement Map-Reduce Auditing for Large Docs & Page-Level Citation Verification** | High | `services/llm.py`, `services/document_service.py`, `schemas/audit.py` | RAG-01, RAG-04 | High |
| **RAG-07** | **Build Automated RAG Evaluation Suite (Recall@K, MRR, Citation Groundedness)** | Medium | `tests/eval/`, `scripts/run_rag_eval.py` | RAG-04, RAG-06 | Medium |

### Acceptance Criteria & Testing (Phase 4)
- **RAG-01/02/03:** A 150-page PDF is parsed into overlapping chunks with `page_number` and `section_title`, embedded in batches, and indexed in `document_chunks` without truncation.
- **RAG-04/05:** Hybrid search (cosine + full-text RRF) retrieves exact legal terms/clauses *and* semantic matches, expands adjacent context, and reranks top candidates.
- **RAG-06:** Q&A answers include verified `page_number` + `chunk_id` + verbatim quote; ungrounded claims are caught and flagged.
- **RAG-07:** Golden dataset eval script outputs Recall@5, MRR, and Citation Accuracy metrics.

---

## Phase 5: Backend & Frontend Refactoring

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **BE-01** | **Offload Sync `pypdf` Parsing to Threadpool (`asyncio.to_thread`)** | High | `services/parser.py` | ARC-02 | Low |
| **BE-02** | **Align Backend/Frontend Timeouts or Implement Async Audit Job Status (`202`)** | High | `frontend/src/api/client.js`, `services/llm.py`, `api/routes/documents.py` | SEC-03 | Medium |
| **FE-01** | **Add Delete Confirmation Modal & Client-Side File/Drop Validation** | High | `frontend/src/components/HistoryList.jsx`, `frontend/src/components/UploadPanel.jsx` | None | Low |
| **FE-02** | **Refactor `App.jsx` State into Custom Hooks (`useDocuments`) & Update Branding** | Medium | `frontend/src/App.jsx`, `frontend/src/hooks/`, `frontend/index.html` | ARC-05 | Medium |
| **FE-03** | **Add Page-Cited Q&A Thread, Retrieval Inspector, Search/Filter & Report Export** | Medium | `frontend/src/components/AuditReportView.jsx`, `GroundedQaPanel.jsx`, `HistoryList.jsx` | API-02, RAG-06 | Medium |

---

## Phase 6: Testing & QA

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **QA-01** | **Expand Backend Unit, Integration & API Tests (Auth, Rollbacks, Hybrid Retrieval)** | High | `tests/unit/`, `tests/api/`, `tests/integration/` | ARC-03, SEC-02, RAG-04 | Medium |
| **QA-02** | **Set Up Vitest + React Testing Library for Frontend Components** | High | `frontend/package.json`, `frontend/src/__tests__/` | FE-01 | Medium |
| **QA-03** | **Add End-to-End Smoke Tests (Playwright) for Upload -> Audit -> RAG Q&A -> Delete** | Medium | `tests/e2e/` | FE-02, SEC-02 | Medium |

---

## Phase 7: Docker & CI/CD

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **OPS-01** | **Create Multi-Stage Backend & Frontend Dockerfiles + `.dockerignore`** | High | `Dockerfile`, `frontend/Dockerfile`, `.dockerignore` | ARC-01, DB-01 | Medium |
| **OPS-02** | **Create `docker-compose.yml` (App + `pgvector/pgvector:pg16` + Nginx)** | High | `docker-compose.yml`, `docker/nginx.conf` | OPS-01, DB-03 | Medium |
| **OPS-03** | **Add GitHub Actions CI Workflow (Ruff, Mypy, Pytest, RAG Eval, ESLint, Vite Build)** | High | `.github/workflows/ci.yml` | QA-01, QA-02 | Low |

---

## Phase 8: Performance, Reliability, Docs & Handover

| ID | Task | Priority | Affected Files | Dependencies | Complexity |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **REL-01** | **Add Structured JSON Logging & Request-ID Correlation Middleware** | High | `core/logging.py`, `main.py` | ARC-01 | Low |
| **REL-02** | **Add Database Backup/Restore Script & Rollback Runbook** | Medium | `scripts/backup_db.sh`, `docs/DEPLOYMENT.md` | OPS-02 | Low |
| **DOC-01** | **Author Comprehensive `README.md` (Architecture, RAG Pipeline, Setup, Eval Metrics)** | High | `README.md` | OPS-02, RAG-07 | Low |
| **DOC-02** | **Author `docs/DEPLOYMENT.md` & `docs/CLIENT_HANDOVER.md`** | Medium | `docs/DEPLOYMENT.md`, `docs/CLIENT_HANDOVER.md` | All above | Low |
