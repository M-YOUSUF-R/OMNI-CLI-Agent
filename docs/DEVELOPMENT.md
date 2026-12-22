# OMNI Development Guide

Practical guide for working on this repository: architecture, current strategies,
conventions, testing, security model, and the roadmap.

---

## 1. Overview

OMNI is a local-first AI agent platform with two front ends over one shared agent core:

- **CLI** (`cli/`) — Rich terminal chat with streaming Markdown, tool approvals, and RAG tools.
- **Web** (`web/`) — FastAPI backend with SSE streaming plus a React/Vite studio UI.

Model providers are accessed through OpenAI-compatible APIs: OpenRouter, Google Gemini,
FreeAI, and local Ollama. Documents are indexed in ChromaDB.

---

## 2. Repository layout

```
Open-Agents/
├── cli/                        # Terminal app
│   ├── main.py                 # Rich REPL, streaming render loop, slash commands
│   ├── agent.py                # Model factories + agent builder
│   └── utils/                  # LangChain tools (search, RAG, files, PDF, time…)
├── web/
│   ├── backend/                # FastAPI service
│   │   ├── main.py             # App, CORS, static frontend mount
│   │   ├── routers/            # health, models, chat, knowledge, gates, planner, system
│   │   ├── services/           # agent manager, workspace tools, temp files, PDF, Chroma
│   │   └── tests/              # Plain-python smoke/regression scripts
│   └── frontend/               # React 19 + Vite + Tailwind v4
│       └── src/
│           ├── components/     # Chat, header, inspector, vault, saved chats
│           ├── services/api.js # Typed-ish API client with SSE parsing
│           └── utils/          # crypto vault, chat export, chat memory
├── chroma_db/                  # Persistent vector store (gitignored)
├── GTK3-Runtime Win64/          # GTK runtime for WeasyPrint on Windows (gitignored)
├── docs/                       # Architecture and development docs
├── pyproject.toml / uv.lock     # Dependency source of truth
└── .env                        # Secrets (gitignored)
```

---

## 3. Architecture

### Shared agent core
- `cli/agent.py` owns the model factories (`createOpenRouteModel`,
  `createGeminiModel`, `createFreeAIModel`, `createOllamaModel`) and `build_agent`.
- Tools live in `cli/utils/` and are reused by the web backend.
- Every provider factory validates that a key exists and raises a readable error early.

### CLI
- `cli/main.py` runs an async loop with `PromptSession`.
- The agent streams with `stream_mode="messages"`.
- Markdown is re-rendered at most ~20 times per second (`render_interval = 0.05`),
  with a guaranteed final paint. Re-rendering every token is O(n²) in answer length.
- Memory is a LangGraph `InMemorySaver` for the process (`free-agent-session` thread).

### Web backend
- `web/backend/services/agent_service.py` owns `AgentManager` (model selection,
  streaming, HITL gates, temporary files, chat memory).
- **Per-chat memory**: one process-wide `InMemorySaver`; each chat uses its session
  UUID as the LangGraph `thread_id`. The agent graph is rebuilt per request, but the
  checkpointer is shared, so messages of the same chat see each other.
- **Portable memory**: a saved chat can be imported. Imported messages are queued and
  seeded into the thread on the next message (`_apply_pending_import`), so importing
  needs no model call or API key.
- SSE events: `start`, `meta`, `token`, `tool_call`, `tool_result`, `done`, `error`.
- HITL gates pause tool calls in the graph; the frontend approves/rejects by gate id.
- **Weaviate Cloud**: `cli/utils/create_rag.py` owns the shared `weaviateClient()`
  connection (`WEAVIATE_URL`, `WEAVIATE_API_KEY`) and uses `text2vec-weaviate` for
  server-side embeddings. The local ChromaDB client remains only for legacy health
  diagnostics.
- **Temporary files**: `TemporaryFileManager` uses one lock per chat session plus a
  registry lock for store setup, with two selectable backends (`services/temporary_file_stores.py`):
  - `TEMP_FILE_BACKEND=weaviate` (default): shared `TemporaryFileChunk` Weaviate
    collection with `text2vec-weaviate`, filtered by `session_key` and `file_id`.
  - `TEMP_FILE_BACKEND=ollama`: original per-session Chroma `EphemeralClient` +
    local `OllamaEmbeddings` (`nomic-embed-text:latest`). Requires Ollama running.
- **PDF export**: chat Markdown → sanitized HTML → WeasyPrint
  (`services/chat_pdf.py`). The GTK DLL directory is registered on Windows before the
  WeasyPrint import.

### Web frontend
- React 19 + Vite + Tailwind v4, single-page studio layout.
- Markdown answers use `react-markdown` + `remark-gfm`; the renderer is memoized by
  content so streaming only re-parses the changing message.
- Rendered Markdown images have a Save action that uses the native save dialog
  (File System Access API) with a download fallback, mirroring the CLI file writer.
- Streamed tokens are batched into one state update per animation frame.
- The auto-scroll follows only when the user is near the bottom and is coalesced to
  one scroll per frame.
- API keys live in an AES-GCM vault in `localStorage` (`utils/cryptoVault.js`) and are
  sent as ephemeral headers (`X-OpenRouter-Key`, `X-Gemini-Key`, `X-FreeAI-Key`).
- Saved chats are JSON records in `localStorage` (`utils/chatMemory.js`).

---

## 4. Current strategies

### Provider strategy
- One OpenAI-compatible surface for every cloud provider; Ollama for local.
- Keys come from `.env` or per-request headers/body (never persisted server-side).
- The active model is server state (`/api/models/select`); the frontend also syncs it.

### HITL risk model
- Risk tiers: `critical`, `high`, `medium`, `low`.
- `strict`: approve every tool.
- `safe` (default): auto-run read-only tools, ask before writes/network/destructive work.
- `auto`: no approvals for ordinary tools. **Critical-risk tools always require
  approval**, even in Full Auto.
- Denied calls return an explicit rejection message to the model so it can re-plan.

### Async rules (FastAPI)
- Never run CPU/IO-heavy work directly in `async def` routes or async generators.
  Use `await asyncio.to_thread(...)` (PDF parsing, embeddings, Chroma setup).
- Sync `def` routes are fine for heavy work: FastAPI runs them in a threadpool.
  Do not make them `async def` without moving the work off the loop.
- Streaming generators must not block; keep the event loop free between yields.
- Shared mutable state needs a lock. Current locks: `AgentManager._pending_lock`,
  `TemporaryFileManager` per-session/registry locks, `planner.plan_lock`,
  `chroma_client._lock`.
- Prefer per-session locks over one global lock so chats don't serialize.

### Performance rules
- Accumulate streamed text in lists and `"".join(...)` once; avoid `+=` in hot loops.
- Throttle expensive renders; always paint the final state.
- Cache process-wide singletons (Chroma client, embeddings) when they are stateless.
- Batch token state updates with `requestAnimationFrame` in the UI.
- Poll only while the tab is visible; pause intervals when `document.hidden`.

### Data strategy
- `chroma_db/` is the long-term document memory.
- Chat memory is short-lived process memory plus optional user-saved JSON.
- Uploaded files are scoped to one message; the server copy is cleared on reset/unload.

---

## 5. Setup and commands

```bash
# One-time
uv sync                                  # installs from pyproject + uv.lock

# CLI
uv run cli/main.py

# Web backend (serves web/frontend/dist at http://127.0.0.1:8000)
uv run uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend dev server (proxies /api and /health to :8000)
cd web/frontend
npm run dev

# Frontend production build
cd web/frontend
npm run build
```

Environment (`.env` at the repository root):

```env
OPEN_ROUTE_API_KEY=
GEMINI_API_KEY=
FREEAI_API_KEY=
```

`uv` must be on `PATH` (installed in `%USERPROFILE%\.local\bin` on Windows).
The project venv also has pip bootstrapped via `python -m ensurepip`.

---

## 6. Testing and verification

There is no pytest dependency; tests are small runnable scripts plus Node's
built-in test runner.

```bash
# Backend
.venv\Scripts\python.exe web/backend/tests/smoke_api.py
.venv\Scripts\python.exe web/backend/tests/test_chat_memory.py
.venv\Scripts\python.exe web/backend/tests/test_temporary_files_concurrency.py

# Frontend
cd web/frontend
npm run lint
npm test
npm run build
```

- `smoke_api.py`: health, models, planner, validation errors, gate decisions,
  PDF export, chat memory import/clear.
- `test_chat_memory.py`: seeds a thread with saved messages and proves the model
  receives them on the next turn (fake local model).
- `test_temporary_files_concurrency.py`: multi-session and same-session locking,
  plus lock-registry cleanup.
- Node tests cover `chatExport`, `cryptoVault`, and `chatMemory`.

Before pushing: run all of the above. Also run `compileall`:

```bash
.venv\Scripts\python.exe -m compileall -q cli web\backend
```

---

## 7. Conventions

### Python
- Imports: `web.backend.*` for web modules, `cli.*` for shared agent code.
- Resolve project paths from `__file__`, never from the process CWD.
- Validate external input with Pydantic; validate session IDs as UUIDs.
- Raise `HTTPException` for client errors; never leak API keys in messages.
- Keep blocking work out of async functions (see async rules).
- Prefer `with lock:` scopes that only cover shared state, not network calls.

### Frontend
- Components in `src/components`, one purpose each.
- Use the `Spinner` component for busy buttons; disable the control while its
  action runs and guard against re-entry (per-action/per-format, not globally).
- Icon-only controls need `aria-label`; dialogs need focus trap, Escape, and
  focus restoration; status messages use `role="status"` / `role="alert"`.
- Memoize expensive renders by primitive props (`MarkdownContent`).
- Use targeted transitions (`transition-colors`, `transition-transform`) rather
  than `transition-all`.
- Respect `prefers-reduced-motion`.

---

## 8. Security model and known limitations

### In place
- Workspace file tools are path-bounded to the repository root and reject
  absolute paths and traversal. `.env*`, `.git`, `.venv`, `node_modules`,
  `GTK3-Runtime Win64`, `__pycache__` and `.freebuff` are blocked for read/write.
- The CLI file reader is confined to the current working directory with the same
  protected-path rules; the writer keeps file names inside the dialog-selected folder.
- Uploads are size-capped (10 MB/file, 25 MB total in chat; 25 MB knowledge),
  limited to known extensions, and capped by PDF pages and chunk counts.
- Page extraction accepts only public http(s) URLs and blocks localhost,
  private, link-local, and reserved addresses (basic SSRF protection).
- PDF HTML is sanitized with an allowlist (no raw HTML, images, styles, scripts).
- API keys are not written to disk by the backend; the browser vault is AES-GCM
  with PBKDF2 (100k rounds).
- CORS defaults to localhost origins (`OMNI_CORS_ORIGINS` to extend), no credentials.
- `TrustedHostMiddleware` rejects non-local `Host` headers by default
  (`OMNI_ALLOWED_HOSTS` to extend), which blocks DNS-rebinding pages.
- HITL gates provide an approval boundary around risky tools; critical tools
  cannot be auto-approved by a request.

### Known limitations (deliberate, for a local tool)
- **No authentication.** The API must stay bound to `127.0.0.1`. Host checking
  and CORS reduce browser-based abuse, but do not protect a directly reachable API.
  Add a bearer token before any non-local deployment.
- **CORS/Host checks are not authorization.** They reduce drive-by browser access
  but do not protect against local processes.
- **Client vault is not XSS-proof.** Device-entropy fallback is weaker than a user
  passphrase; any script running on the origin can read decrypted keys in memory.
- **Saved chats are plaintext** in `localStorage` (API keys remain in the vault).
- **Imported chat memory is trusted** as prior conversation. Only import files you
  created.
- **Chat memory is in-process.** It is lost on backend restart; re-import a saved
  chat to continue.
- **Agent context grows with the conversation.** There is no summarization or
  token budget yet.
- **SSRF protection is DNS-check based**, so a determined DNS-rebinding attack is
  still theoretically possible.
- **Permission mode is client-chosen** for ordinary tools; critical tools still
  force approval. This is fine for the local operator, not for multi-tenancy.
- **Tool-gate IDs are random but not session-bound.** A leaked gate ID could be
  decided by another local chat; adding owner checks is on the roadmap.
- **Temporary file stores grow per session** until reset/unload (per-session chunk
  caps limit the damage, but idle sessions are not evicted yet).

---

## 9. Performance notes

- Web streaming: token text is list-joined; SSE is flushed per event; export
  work runs in the threadpool.
- CLI streaming: Markdown render is throttled (~20 fps) and the last frame is
  always painted.
- Frontend: memoized Markdown per message, rAF-batched tokens, coalesced scroll,
  hidden-tab polling paused.
- Chroma: shared persistent client; per-session locks; only client creation is
  serialized.
- Known cost centres: embedding calls to Ollama, WeasyPrint PDF rendering,
  Chroma collection scans, and long agent contexts.

---

## 10. Roadmap

Near-term:
- Token budgeting and conversation summarization (compact old turns).
- Persist chat memory with a SQLite LangGraph checkpointer.
- Optional API token + TLS for non-local deployments.
- Encrypt browser-saved chats with the existing vault.
- Page-count/parse-time caps for uploaded PDFs.
- Per-request cancellation for all long-running exports.

Later:
- React component tests (Vitest + Testing Library) and a Playwright E2E flow.
- Structured logging/metrics instead of simulated telemetry.
- WebSocket transport as an alternative to SSE.
- i18n and a mobile-first layout pass.
- Packaging (single executable / Docker image).

---

## 11. Troubleshooting

| Symptom | Cause / fix |
| :--- | :--- |
| `uv` not found | Add `%USERPROFILE%\.local\bin` to PATH or restart the terminal. |
| `No module named pip` | `.venv\Scripts\python.exe -m ensurepip --upgrade`. |
| `ModuleNotFoundError` after `uv run` | `uv sync`; the lock file is the source of truth. |
| WeasyPrint DLL error | Ensure `GTK3-Runtime Win64/bin` exists; `chat_pdf.py` registers it. |
| Embedding failures | Start Ollama and pull `nomic-embed-text:latest`. |
| Frontend shows API offline | Start the backend on `127.0.0.1:8000`. |
| PDF export 404 | Restart the backend so the export route is loaded. |
