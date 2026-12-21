# DocsQA

![CI](https://github.com/Navami05/docsqa/actions/workflows/ci.yml/badge.svg)

Chat with your own documents. Upload PDFs, text or Markdown files, ask questions in a chat, and get answers that cite the exact source passages. Each user has a private account, and their documents and chat history are saved and can be reopened later.

![DocsQA chat with cited sources](docs/demo.png)

## Features

- Register and log in (JWT authentication, Argon2 password hashing)
- Upload PDF, TXT and MD files, processed in the background with a live status indicator
- Chat about one document or all of them, with answers grounded in retrieved passages
- Inline citations `[1]`, `[2]` linked to the source file, page and snippet
- Refuses to answer ("I couldn't find that in your documents") when retrieval is weak
- Saved conversations: reopen any past chat with its sources
- Duplicate uploads are detected by content hash (per user)
- Strict per-user isolation across the database, file storage and vector search

| Refuses when it has no evidence | Detects duplicate uploads |
|---|---|
| ![Refusal](docs/refusal.png) | ![Duplicate upload](docs/duplicate.png) |

## Architecture

```mermaid
flowchart LR
  U[Streamlit UI] -->|HTTP + JWT| A[FastAPI]
  A --> D[(SQLite: users, documents, chats)]
  A --> V[(Chroma vectors, filtered by user_id)]
  A --> G[Gemini API]
  F[Upload] --> C[Extract, chunk, filter] --> E[Local embeddings] --> V
```

1. **Ingestion:** an upload is validated, hashed, and saved under a random name. A background task extracts text, splits it into overlapping chunks, drops very short or symbol-heavy chunks, embeds each chunk locally (`all-MiniLM-L6-v2`) and stores the vectors. A document becomes `ready` only once it is searchable.
2. **Question answering:** the question is embedded and the nearest chunks are retrieved **only from the logged-in user's documents**. Chunks below a relevance threshold are dropped. If none remain, the app answers that it couldn't find anything and never calls the model. Otherwise Gemini answers from numbered sources, and the answer and its sources are saved.

## Security design

- Passwords are hashed with Argon2, and sessions use short-lived signed JWTs. The app refuses to start with a signing secret shorter than 32 characters.
- Every query filters by the authenticated user's id. Other users' documents and chats return `404`, not `403`, so ids can't be probed.
- Vector search requires a `user_id` argument, so a cross-user search can't be written by accident.
- Uploads are limited by type and size, the PDF signature is checked, filenames are replaced by random stored names, and path traversal is neutralised.
- Login, upload and chat are rate limited (sliding window, per IP or per user, with a `Retry-After` header).
- Retrieved text is passed to the model as untrusted data, with instructions to ignore commands found in documents. This reduces prompt injection but doesn't eliminate it.
- Logs contain ids, counts and timings only, never questions, answers or document text.
- Automated tests cover isolation between users for documents, search and chats.

## Reliability

- Temporary model errors (HTTP 429 and 5xx) are retried with exponential backoff and jitter, then reported as "busy" rather than "broken".
- Documents left in `processing` by a server restart are marked failed at startup, so they can be re-uploaded.
- A model failure saves nothing, so chat history stays consistent.

## Tech stack

Python, FastAPI, SQLAlchemy (SQLite), Chroma, sentence-transformers, Gemini API, Streamlit, pytest, ruff, Docker, GitHub Actions.

## Setup

Requires Python 3.10+.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-ml.txt -r requirements-ui.txt
```

Create a `.env` file in the project root (never commit it):

```
JWT_SECRET=<random string: python -c "import secrets; print(secrets.token_hex(32))">
GEMINI_API_KEY=<free key from aistudio.google.com>
GEMINI_MODEL=gemini-3.5-flash-lite
MIN_SCORE=0.45
```

`.env.example` lists the variable names. Other settings (chunk size, rate limits, retry counts) have defaults in `app/config.py` and can be overridden the same way.

## Run

Terminal 1, the API: `uvicorn app.main:app --reload`
Terminal 2, the UI: `streamlit run frontend/app.py`

The UI opens at http://localhost:8501, and the interactive API docs are at http://127.0.0.1:8000/docs.

## Run with Docker

```powershell
docker compose up --build
```

Then open http://localhost:8501. The API and UI run from one image (CPU-only PyTorch, embedding model included), and data is kept in a Docker volume. The `.env` file supplies the secrets and is never copied into the image.

## Tests and CI

```powershell
python -m pytest -q
```

79 tests cover authentication, upload validation, duplicate detection, chunking and the quality filter, per-user isolation, search, chat behaviour (including model failure and the no-sources path), rate limiting, retries, startup recovery, the UI's API client and the evaluation metrics. Embeddings and the language model are replaced with fakes, so the suite runs offline. GitHub Actions runs ruff and the tests on every push and pull request, and builds the Docker image when Docker files change.

## Evaluation

Retrieval was benchmarked on the FastAPI documentation (commit `a11076c7e22a1d756f3641e7e4a8d8b4b886b229`, MIT license): 30 answerable questions, each labelled with the page that contains the answer, plus 10 off-topic questions. A question counts as a hit if a chunk from a correct page is in the top-k retrieved chunks.

| Experiment | Chunks | hit@1 | hit@5 | MRR | best min_score |
|---|---|---|---|---|---|
| baseline (800 chars, overlap 150) | 2432 | 67% | 93% | 0.77 | 0.45 |
| hybrid BM25 + vector (RRF) | 2432 | 63% | 90% | 0.73 | 0.45 |
| drop chunks under 80 chars | 2429 | 67% | 93% | 0.77 | 0.45 |
| hybrid + drop short | 2429 | 63% | 90% | 0.73 | 0.45 |
| 400 chars, overlap 80 | 4960 | 77% | 93% | 0.83 | 0.50 |
| 1200 chars, overlap 200 | 1592 | 70% | 93% | 0.79 | 0.45 |
| 400 chars, changelog excluded (exploratory) | 2539 | 77% | 93% | 0.84 | 0.50 |

The application defaults (400-character chunks with 80 overlap, `min_score` 0.45, `top_k` 8) were chosen from these results. `min_score` 0.45 kept every valid question in the benchmark at 400 characters; 0.50 had the best balance but refused one.

**Findings**
- hit@5 stayed at 90-93% in every configuration, so settings mostly changed which questions failed.
- 400-character chunks ranked the correct page first more often (hit@1 67% to 77%, MRR 0.77 to 0.83), but also introduced two new misses while fixing two old ones, so the gain is within the noise of a 30-question set.
- A simple BM25 + vector hybrid did not outperform vector-only retrieval.
- Dropping very short chunks affected only 3 of 2,432 chunks in this benchmark. The problem it targets (title-only slides) occurred in slide-style PDFs; on one lecture PDF the filter removed 5 title-only chunks and kept 94, which I inspected manually rather than benchmarked.
- Excluding the changelog page did not help (hit@1 77%, hit@5 93%), so it was not the cause of the remaining misses. The persistent path-parameters miss occurs even though the page has a section that closely matches the question, which points to limits of the embedding model. The cookie miss is a near-miss between related pages.

**Limitations of the evaluation:** 30 questions (one question is 3.3 points), page-level relevance rather than passage-level, a single corpus of English technical documentation, retrieval only (answer quality was not scored), and the last experiment was run after seeing the misses.

Reproduce with `python -m evaluation.run --name baseline` (see `evaluation/`).

## Known limitations

- Scanned or image-only PDFs have no text layer and are marked as failed (no OCR). Poor text layers produce garbled chunks, and the quality filter cannot detect garbled text made of letter-like fragments.
- Dropping title-only chunks also drops the slide heading, which could hurt questions that match only the heading.
- Background processing runs inside the API process. Documents interrupted by a restart are marked failed at startup so they can be re-uploaded, but a job queue would resume them.
- Rate limits are kept in memory, so they are per process and reset on restart. In the Docker setup the API sees every request as coming from the UI container, so the per-IP login limit is shared by all users.
- Duplicate detection has no database-level constraint, so two identical uploads sent at the same instant could both succeed.
- The model call has no explicit request timeout.
- The UI keeps the login in the browser session, so refreshing the page logs the user out.
- SQLite and a local vector store suit a demo. A production setup would use Postgres and a hosted vector database, plus schema migrations.

## Future work

- Align chunk overlap to word boundaries (it can currently start mid-word) and re-run the benchmark
- A stronger embedding model or a cross-encoder reranker; stripping code-include placeholders before chunking
- OCR for scanned PDFs, persistent login, and a job queue for ingestion
- Passage-level evaluation and scoring of answer faithfulness

## License

MIT. The FastAPI documentation in `data/corpus/` is used for evaluation under its own MIT license (see `data/corpus/FASTAPI_LICENSE.txt`).
