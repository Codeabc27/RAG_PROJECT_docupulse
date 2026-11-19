# DocuPulse — Smart Document Checker & Q&A Assistant







**DocuPulse** is a web app that reads long PDFs, contracts, and text files for you, finds hidden risks or missing rules, and lets you ask questions about any file—with **exact page numbers and verified quotes** to prove every answer.

---

## Why I Built This

Reading a 50-page contract or company policy takes hours, and basic AI chatbots often guess or make up answers. **DocuPulse** solves both problems:

- **Full Document Review:** Reads every page, writes a short summary, lists key duties, flags risks (`Low` / `Medium` / `High`), and points out standard clauses that are missing.
- **Answers With Proof (Advanced RAG):** Instead of guessing, DocuPulse searches your document for the exact paragraphs that match your question, reads the surrounding lines for context, and answers using only what is written in your file.
- **Private & Secure:** Every user has their own password-protected account. You can only view, search, export, and delete your own documents.

---

## How It Works

```mermaid
flowchart LR
    A["1. Upload PDF / MD / TXT"] --> B["2. Read & Clean Text (Page by Page)"]
    B --> C["3. Split into Overlapping Chunks"]
    C --> D["4. Create AI Embeddings & Save to DB"]
    D --> E["5. Generate Risk & Summary Report"]
    F["6. Ask a Question"] --> G["7. Search by Meaning + Exact Words"]
    G --> H["8. Answer + Verify Exact Quote & Page"]
```

1. **Smart Splitting:** Long files are split into overlapping pieces ("chunks") with their page numbers and section headings saved, so nothing gets cut off.
2. **Two-Way Search (Hybrid Search):** When you ask a question, DocuPulse searches by **meaning** (AI embeddings) *and* by **exact words** (keyword search), then merges both results using **Reciprocal Rank Fusion (RRF)** so it never misses specific numbers, dates, or legal terms.
3. **Context Expansion:** For the best matches, DocuPulse also pulls the chunk right before and right after so sentences aren't cut in half.
4. **Quote Checker:** Before showing a risk or answer, the server checks that the quote actually exists word-for-word in your document.
5. **One-Click Export:** Download any audit report as a clean Markdown (`.md`) or JSON file.

---

## Tech Stack

| Part | Tools Used |
| :--- | :--- |
| **Backend (Server)** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 |
| **AI & Search (RAG)** | Google Gemini (`gemini-2.5-flash`, `gemini-embedding-001`), Hybrid RRF Search, `pypdf` |
| **Database** | SQLAlchemy (Async), Alembic migrations, SQLite (local), PostgreSQL + `pgvector` (Docker) |
| **Security** | JWT login tokens (`PyJWT`), PBKDF2 password hashing, rate limiting, PDF magic-byte checks |
| **Frontend (Website)** | React 19, Vite, Tailwind CSS v4 |
| **DevOps & Testing** | Docker, Docker Compose, Nginx, GitHub Actions CI, `pytest`, `mypy`, `ruff` |

---

## Project Structure

```text
docupulse/
├── .github/workflows/ci.yml   # Automated lint, type-check, test, and build pipeline
├── alembic/                   # Database table setup and migrations
├── docker/nginx.conf          # Reverse proxy serving the React app and /api routes
├── docs/                      # Technical audit & implementation roadmap
├── frontend/                  # React + Tailwind web app
│   ├── Dockerfile             # Multi-stage frontend build
│   └── src/
│       ├── api/client.js      # Authenticated API client
│       └── components/        # AuthPanel, UploadPanel, HistoryList, AuditReportView, GroundedQaPanel
├── src/docupulse/
│   ├── main.py                # FastAPI app setup, middleware, error handlers
│   ├── api/                   # Auth, document, and health endpoints
│   ├── core/                  # Config, database, passwords/JWT, rate limiter, logging
│   ├── models/                # Database tables (users, documents, chunks, qa_messages)
│   ├── repositories/          # Database queries and hybrid RRF search
│   ├── schemas/               # Request/response data models
│   └── services/              # File parser, chunker, embeddings, retrieval, Gemini AI
├── tests/
│   ├── eval/run_rag_eval.py   # Search accuracy checker (Recall@K & MRR)
│   └── test_*.py              # Automated unit, auth, security, and API tests
├── Dockerfile                 # Multi-stage backend image
├── docker-compose.yml         # Runs Postgres (pgvector) + FastAPI + Nginx together
└── pyproject.toml             # Python dependencies and tool settings
```

---

## Run Locally (Step by Step)

### What You Need
- Python `3.11+` and [`uv`](https://docs.astral.sh/uv/)
- Node.js `18+` and `npm`
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/)

### 1. Clone & Add Your API Key
```bash
git clone https://github.com/<your-username>/docupulse.git
cd docupulse
cp .env.example .env
```
Open `.env` and set your `GEMINI_API_KEY` (and keep `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`).

### 2. Start the Backend
```bash
uv sync --extra dev
uv run alembic upgrade head
uv run python main.py
```
The API is now live at `http://localhost:8000` (interactive docs at `http://localhost:8000/docs`).

### 3. Start the Website
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`**, create an account, upload a `.pdf`, `.md`, or `.txt` file, and try asking questions!

---

## Run Tests & Quality Checks

```bash
# Run all backend tests
uv run pytest -v

# Check RAG search accuracy (Recall@3 & MRR)
uv run python -m tests.eval.run_rag_eval

# Check Python code style and types
uv run ruff check src tests
uv run mypy src

# Check and build the React website
cd frontend
npm run lint
npm run build
```

---

## Run with Docker (Production)

1. In `.env`, set `ENVIRONMENT=production`, a strong random `SECRET_KEY`, your `GEMINI_API_KEY`, and `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`.
2. Start the full stack (`pgvector/pgvector:pg16` + FastAPI + Nginx):
   ```bash
   docker compose up --build -d
   ```
3. Open `http://localhost` in your browser (health check at `http://localhost/api/v1/health/ready`).

---

## Main API Endpoints

| Action | Endpoint | Login Needed? |
| :--- | :--- | :---: |
| Check server & database status | `GET /api/v1/health/ready` | No |
| Create an account | `POST /api/v1/auth/register` | No |
| Sign in | `POST /api/v1/auth/login` | No |
| Get current user | `GET /api/v1/auth/me` | Yes |
| Upload & check a document | `POST /api/v1/documents/audit` | Yes |
| List or search your documents | `GET /api/v1/documents?q=...` | Yes |
| View a saved report | `GET /api/v1/documents/{id}` | Yes |
| Ask a question (Hybrid RAG) | `POST /api/v1/documents/{id}/ask` | Yes |
| View past questions & answers | `GET /api/v1/documents/{id}/qa` | Yes |
| Download report (Markdown / JSON) | `GET /api/v1/documents/{id}/export` | Yes |
| Delete a document | `DELETE /api/v1/documents/{id}` | Yes |

---

## Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` | `development`, `staging`, or `production` |
| `SECRET_KEY` | dev-only fallback | Secret key for signing login tokens (required in production) |
| `GEMINI_API_KEY` | *Required* | Your Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | AI model used for reports and Q&A |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | AI model used for search embeddings |
| `MAX_UPLOAD_SIZE_MB` | `10` | Maximum file upload size in MB |
| `MAX_PDF_PAGES` | `200` | Maximum pages allowed per PDF |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `30` | Max AI requests per user per minute |
| `DATABASE_URL` | `sqlite+aiosqlite:///./docupulse.db` | Database connection string |
