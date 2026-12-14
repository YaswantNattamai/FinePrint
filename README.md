# Fine Print

Upload your lease, insurance policy, phone contract or terms of service, and ask questions in plain
English. Every answer quotes the exact clause it came from, and links to the page in your original
file. If the answer isn't in your documents, Fine Print says so instead of guessing.

Fine Print started as **Document Copilot**, an analyst tool over SEC 10-K filings; the same
architecture was converted for everyday use.

## What it does

- **Upload anything you signed:** PDFs, scanned PDFs and phone photos (OCR'd with a vision model), or text.
- **Key terms on arrival:** a plain-English summary covering money, dates, cancelling, what's covered,
  your obligations and "watch out for", with every point cited.
- **Ask questions:** "Can I end my lease early?", "Is water damage covered?". Answers are grounded in
  your documents only, and every claim carries a source chip that opens the exact wording.
- **Private by default:** each user sees only their own documents (enforced in every query); files
  sit in a private bucket; one click deletes the account and everything in it.

## Stack

| Layer              | Choice                                                     |
| ------------------ | ---------------------------------------------------------- |
| Backend            | Python + FastAPI + PydanticAI                              |
| Frontend           | Vite + React SPA + TypeScript                              |
| Database           | Supabase Postgres (users, chats, documents, chunks)        |
| File storage       | Supabase Storage (private bucket)                          |
| Migrations         | SQLAlchemy models + Alembic                                |
| Retrieval          | Supabase `pgvector` + Postgres full-text search, RRF fused |
| Auth               | Supabase Auth (email)                                      |
| Hosting            | Railway                                                    |
| LLM, OCR, embeddings | OpenAI                                                   |

## Repo layout

```text
├── AGENTS.md           # agent instructions (read first)
├── README.md           # this file
├── backend/            # FastAPI service
└── frontend/           # React SPA (Vite)
```

## Prerequisites

Install these before setting up `backend/` or `frontend/`:

| Tool | Version | Used for | Install |
| ---- | ------- | -------- | ------- |
| [Python](https://www.python.org/downloads/) | 3.12+ | Backend runtime | OS package manager or python.org |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | latest | Backend deps (optional) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Node.js](https://nodejs.org/) | 20+ (LTS) | Frontend toolchain | nodejs.org or `nvm install --lts` |
| [pnpm](https://pnpm.io/installation) | latest | Frontend package manager | `corepack enable && corepack prepare pnpm@latest --activate` |

You also need a [Supabase](https://supabase.com) project and an [OpenAI API key](https://platform.openai.com/api-keys).

## Running locally

**1. Backend (virtual environment in `backend/.venv`)**

```bash
cd backend
python -m venv .venv                     # or: uv sync  (creates the same .venv)
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -e . --group dev             # pip >= 25.1 for --group
cp .env.example .env                     # fill in Supabase + OpenAI values
alembic upgrade head                     # tables, pgvector, indexes, RLS, private storage bucket
pytest                                   # 71 unit tests, no network / DB needed
python app/main.py                       # http://127.0.0.1:8000  (docs at /docs)
```

`python app/main.py` is the Windows-safe entrypoint (psycopg's async driver needs the selector
event loop). On macOS/Linux `uvicorn app.main:app --reload` works too.

**2. Frontend**

```bash
cd frontend
cp .env.example .env                     # API URL + Supabase URL / anon key
pnpm install
pnpm dev                                 # http://localhost:5173
pnpm typecheck && pnpm lint
```

There is no corpus to download any more: sign up, open **My documents**, and upload a file.

## How it works

**Upload.** `POST /documents` checks size, quota and real file type (magic bytes), stores the file
at `{user_id}/{document_id}` in a private bucket, and returns `202`. A background task extracts text
(page by page; pages without a text layer go to the vision model), finds headings and clauses,
chunks, writes a cited key-terms summary, embeds, and marks the document `ready` in one transaction.

**Ask.**

1. The SPA signs in with Supabase Auth and calls `POST /chat/stream` with the user's JWT.
2. FastAPI verifies the JWT with Supabase, checks the hourly question limit, loads the thread history.
3. A PydanticAI agent sees the list of the user's documents (`D1`, `D2`, …) and calls
   `search_documents` (hybrid: pgvector + full-text, fused with RRF, **always filtered to this
   user**, optionally to specific documents). Each passage gets a per-turn label `S1, S2, …`.
4. The answer streams to the browser (AI SDK UI-message-stream protocol) with `[S#]` markers.
5. The grounding validator checks every marker maps to a retrieved passage (or the answer is the
   "I couldn't find this in your documents." refusal). Pass → citations are sent and the turn is
   saved. Fail → an error event; nothing unverified is stored.
