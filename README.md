# DocsQA

Chat with your own documents. Upload PDFs, text or Markdown files, ask questions in a chat, and get answers that cite the exact source passages. Each user has a private account, and their documents and chat history are saved and can be reopened later.

<!-- TODO: add a screenshot or GIF of a chat with expanded citations: ![DocsQA demo](docs/demo.png) -->

## Features

- Register and log in (JWT authentication, Argon2 password hashing)
- Upload PDF, TXT and MD files, processed in the background with a live status indicator
- Chat about one document or all of them, with answers grounded in retrieved passages
- Inline citations `[1]`, `[2]` linked to the source file, page and snippet
- Refuses to answer ("I couldn't find that in your documents") when retrieval is weak
- Saved conversations: reopen any past chat with its sources
- Strict per-user isolation across the database, file storage and vector search
-Duplicate uploads are detected by content hash (per user).

## Architecture

```mermaid
flowchart LR
  U[Streamlit UI] -->|HTTP + JWT| A[FastAPI]
  A --> D[(SQLite: users, documents, chats)]
  A --> V[(Chroma vectors, filtered by user_id)]
  A --> G[Gemini API]
  F[Upload] --> C[Extract and chunk] --> E[Local embeddings] --> V
```

1. **Ingestion:** an upload is validated, saved under a random name, then a background task extracts text, splits it into overlapping chunks, embeds each chunk locally (`all-MiniLM-L6-v2`) and stores the vectors. A document becomes `ready` only once it is searchable.
2. **Question answering:** the question is embedded and the nearest chunks are retrieved **only from the logged-in user's documents**. Chunks below a relevance threshold are dropped. If none remain, the app answers that it couldn't find anything and never calls the model. Otherwise Gemini answers from numbered sources, and the answer and its sources are saved.

## Security design

- Passwords are hashed with Argon2, and sessions use short-lived signed JWTs.
- Every query filters by the authenticated user's id. Other users' documents and chats return `404`, not `403`, so ids can't be probed.
- Vector search requires a `user_id` argument, so a cross-user search can't be written by accident.
- Uploads are limited by type and size, the PDF signature is checked, filenames are discarded in favour of random stored names, and path traversal is neutralised.
- Retrieved text is passed to the model as untrusted data, with instructions to ignore commands found in documents. This reduces prompt injection but doesn't eliminate it.
- Automated tests cover isolation between users for documents, search and chats.

## Tech stack

Python, FastAPI, SQLAlchemy (SQLite), Chroma, sentence-transformers, Gemini API, Streamlit, pytest, GitHub Actions.

## Setup

Requires Python 3.10+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-ml.txt -r requirements-ui.txt
```

## Deploy

Run on any Linux server with Docker:

```bash
git clone https://github.com/Navami05/docsqa.git && cd docsqa
cp .env.example .env        # fill in JWT_SECRET, GEMINI_API_KEY, SIGNUP_CODE, DOMAIN
docker compose -f docker-compose.prod.yml up -d --build
```

Caddy serves the app over HTTPS on `DOMAIN`; only ports 80 and 443 are published. Set `SIGNUP_CODE` so only people you invite can register.