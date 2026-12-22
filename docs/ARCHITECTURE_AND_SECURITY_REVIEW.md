# OMNI Harmonic Agent — Architecture, Changelog & Security Review

This document provides a comprehensive technical overview of the architecture, all recent codebase changes, directory structure, and security measurements implemented for the **OMNI Autonomous Agent Platform**.

---

## 1. Executive Summary

The project has been transformed from a terminal-only CLI script into a production-grade, two-tier system consisting of:
1. **A Modular Python Backend (`web/backend/`)**: Built with FastAPI, LangChain, LangGraph, and ChromaDB. It provides comprehensive health diagnostics, real-time Server-Sent Events (SSE) streaming, dynamic model selection (OpenRouter, Google Gemini, Ollama), and Human-in-the-Loop (HITL) execution governance.
2. **A Cybernetic Harmonic Agent UI (`web/frontend/`)**: Built with React, Vite, and Tailwind CSS. It introduces an interactive agent studio with step reasoning accordions, Human-in-the-Loop tool permission cards (**Approve & Run** / **Reject & Halt**), a ChromaDB vector store inspector, and a client-side cryptographic security vault.
3. **Client-Side Cryptographic Vault (`cryptoVault.js`)**: An AES-GCM 256-bit authenticated encryption vault using the browser's native Web Crypto API (`window.crypto.subtle`). It prevents cross-site scraping and raw credential theft by ensuring API keys are never stored in plaintext in browser storage.

---

## 2. Project Directory Structure

```
Open-Agents/
├── web/
│   ├── backend/
│   │   ├── main.py                     # FastAPI application entry point, CORS, and static mount
│   │   ├── routers/
│   │   │   ├── health.py               # /health, /api/health, /api/health/live, /api/health/ready
│   │   │   ├── chat.py                 # /api/chat/stream (SSE) & /api/chat (REST)
│   │   │   ├── models.py               # /api/models listing & dynamic selection
│   │   │   ├── knowledge.py            # ChromaDB collections, vector search, & document upload
│   │   │   ├── gates.py                # HITL Gate decisions & execution audit trail
│   │   │   ├── planner.py              # Agent reasoning DAG plan & operator steering
│   │   │   └── system.py               # Machine & agent runtime telemetry
│   │   └── services/
│   │       ├── agent_service.py        # LangChain orchestration & tool risk classification
│   │       └── workspace_tools.py      # Workspace-bounded file read, create, and save tools
│   └── frontend/
│       ├── index.html                  # HTML5 shell loading Geist & JetBrains Mono fonts
│       ├── package.json                # Node dependencies & build scripts
│       ├── vite.config.js              # Vite bundler configuration with backend proxy (port 3000 -> 8000)
│       ├── dist/                       # Compiled production build served by FastAPI
│       └── src/
│           ├── main.jsx                # React root mounter
│           ├── App.jsx                 # Top-level Harmonic Agent Studio coordinator
│           ├── index.css               # Tailwind v4 import & custom dark theme tokens
│           ├── components/
│           │   ├── HarmonicHeader.jsx  # Top navigation, model switcher, & vault status
│           │   ├── AgentChat.jsx       # Main conversation canvas, thought drawers, & prompt bar
│           │   ├── ToolPermissionCard.jsx # Interactive Accept / Reject tool permission card
│           │   ├── InspectorPanel.jsx  # Right sidebar (HITL queue, ChromaDB RAG, DAG planner)
│           │   └── SecurityVaultModal.jsx # Web Crypto AES-GCM API key manager modal
│           ├── services/
│           │   └── api.js              # Modular API client with ephemeral header injection
│           └── utils/
│               └── cryptoVault.js      # Browser SubtleCrypto AES-GCM + PBKDF2 vault
├── cli/
│   ├── main.py                         # Rich terminal CLI runner
│   ├── agent.py                        # LLM model factory (supports dynamic API keys)
│   └── utils/                          # Core Agent Tools (LangChain)
│       ├── create_rag.py               # Weaviate Cloud knowledge base creation & search
│       ├── general_search.py           # DuckDuckGo web search tool
│       ├── open_links.py               # Trafilatura web article text extraction
│       ├── write_file.py               # Markdown export & WeasyPrint PDF compiler
│       ├── read_file.py                # Local file content reader
│       ├── timedate.py                 # Clock tool
│       └── wordcount.py                # Text length tool
├── chroma_db/                          # Persistent local ChromaDB vector store
├── pyproject.toml                      # Python project dependencies
├── requirements.txt                    # Python environment requirements
├── Task.md                             # Specification & design theme reference
└── ARCHITECTURE_AND_SECURITY_REVIEW.md # This documentation
```

---

## 3. Detailed Changelog

### A. Backend Enhancements (`backend/`)
- **Health Check APIs (`backend/routers/health.py`)**:
  - `GET /health` and `GET /api/health`: Provides comprehensive component status checks including ChromaDB collection enumeration, configured model providers, RAM usage, CPU load, and uptime in seconds.
  - `GET /api/health/live`: Docker / Kubernetes liveness probe.
  - `GET /api/health/ready`: Readiness probe verifying local vector database readiness.
- **Dynamic API Key Ingestion (`backend/routers/chat.py` & `backend/services/agent_service.py`)**:
  - Added support for client-provided API keys via HTTP headers (`X-OpenRouter-Key`, `X-Gemini-Key`) or the request body.
  - When provided, the agent creates an isolated, ephemeral model instance without permanently saving the key to server disk or environment variables.
- **Tool Risk Classification (`backend/services/agent_service.py`)**:
  - Implemented risk levels for all available tools:
    - `CRITICAL`: `deleteKnowledgeAllCollection`
    - `HIGH`: `deleteKnowledgeByCollection`
    - `MEDIUM`: `createKnowledgeBaseByAI`, workspace file creation/saving, web search and page extraction
    - `LOW`: `searchKnowledgeBase`, `listChromaCollectionName`, workspace file reading, `current_time`, `word_count`
- **Workspace File Tools (`backend/services/workspace_tools.py`)**:
  - Adds tools to read files, create new files without overwriting, and save files (including replacing existing files).
  - All file paths are relative to the repository workspace and resolved paths outside it are rejected.
- **Permission Modes**:
  - **Strict HITL** asks for approval before every tool call.
  - **Safe Auto** automatically runs low-risk read-only tools and asks before file writes, destructive operations, or external web requests.
  - **Full Auto** runs all available tools without approval; file access remains restricted to the workspace.
- **LangChain Integration (`agent.py`)**:
  - Updated `createOpenRouteModel` and `createGeminiModel` to accept an optional `api_key` argument, falling back to `.env` variables if none is provided.

### B. Frontend Implementation (`frontend/`)
- **Harmonic Agent UI Architecture**:
  - Built with React and Vite using the custom cybernetic color palette (`#10141a` background, `#1c2026` surface container, `#38bdf8` cyan primary, `#f59e0b` amber tertiary, and `#c0c1ff` secondary).
- **Rich Markdown Engine (`react-markdown` + `remark-gfm`)**:
  - Formatted tables with header highlighting, border cells, and responsive horizontal scrolling.
  - Image rendering (`![caption](url)`) with styled containers, captions, and load-error boundaries.
  - Code blocks with syntax badge and a one-click **Copy to Clipboard** button.
  - Sanitized external links opening safely with `target="_blank"` and `rel="noopener noreferrer"`.
- **Batch Tool Approvals ("Accept All" Button)**:
  - Added an **"Accept All (N)"** button in both the chat stream and the Inspector sidebar.
  - Enables operators to batch-approve multiple pending tools in one click, alongside individual **Approve & Run** and **Reject & Halt** controls.
- **Dynamic Model Resolution Badge (Specialized for `openrouter/free`)**:
  - OpenRouter dynamically routes queries to different models (e.g., `meta-llama/llama-3.3-70b-instruct:free`, `deepseek/deepseek-r1:free`, `mistralai/mistral-7b-instruct:free`, `google/gemini-2.0-flash-exp:free`).
  - The backend inspects `chunk.response_metadata` and `chunk.additional_kwargs` for the actual model slug and emits `event: meta` SSE events.
  - The UI displays an elevated chip with a CPU icon showing the exact resolved model name on every agent response, indicating the routing path (e.g., `meta-llama/llama-3.3-70b-instruct:free routed via openrouter/free`) and an engine badge in the message footer.
- **Client-Side Cryptographic Vault (`cryptoVault.js` & `SecurityVaultModal.jsx`)**:
  - Uses the browser's `window.crypto.subtle` API to encrypt API keys before storing them in `localStorage`.
- **Right Inspector Panel (`InspectorPanel.jsx`)**:
  - Collapsible drawer offering:
    1. **HITL Queue**: Live queue of tool calls awaiting operator review with single and batch approval controls. Safe Auto tools run without appearing as permission requests; a new pending request opens the Inspector on the HITL tab.
    2. **ChromaDB Vector Store Explorer**: Direct collection listing, document search, and file upload (`.pdf`, `.txt`, `.md`).
    3. **Planner & Steer DAG**: Visual multi-step reasoning timeline with human steering injection.
  - **Chat actions**: Copy an individual message, selected messages, or the full conversation; download selected or full chat as Markdown, PDF, or JSON.
  - **Temporary chat uploads**: PDF, Markdown, and JSON files are embedded with the configured local Ollama model in an in-memory Chroma collection scoped to the chat. The composer provides per-file removal; sending a prompt clears its attachment chips but keeps the indexed context until chat reset. Each prompt stores its source IDs, so rerunning it searches the same files even if other files were uploaded later. The collection is also cleared when the page closes and is never added to the persistent knowledge base.
  - **Prompt rerun**: The latest user prompt has a rerun action. It resends the original prompt with its original temporary file sources.

---

## 4. Security Architecture & Safeguards

### A. Client-Side Cryptographic Vault (`cryptoVault.js`)

| Threat | Safeguard Mechanism |
| :--- | :--- |
| **Plaintext Credential Theft** | Keys are encrypted using **AES-GCM (256-bit)** before being written to storage. Plaintext is never stored on disk. |
| **Dictionary & Brute-Force Attacks** | Keys are derived using **PBKDF2 with SHA-256** across **100,000 iterations**. |
| **Replay & Static Ciphertext Attacks** | A unique, cryptographically random **16-byte salt** and **12-byte initialization vector (IV)** are generated for every save operation via `window.crypto.getRandomValues()`. |
| **Cross-Site Scripting (XSS) Leakage** | Decrypted keys are retained exclusively in React's component memory during active sessions and transmitted only over ephemeral HTTP headers. |
| **Visual Shoulder Surfing** | Keys are masked in the UI (e.g. `sk-or-••••••••4a5a`) with toggleable visibility. |
| **Emergency Credential Purge** | A one-click **"Purge Vault"** action completely removes all stored ciphertexts from `localStorage`. |

#### Vault Cryptographic Flow
```
User Input (OpenRouter / Gemini API Keys)
           │
           ▼
[PBKDF2 Derivation: 100k rounds + Salt (16B) + Passcode / Device Entropy]
           │
           ▼
[AES-GCM 256-bit Encryption with Random IV (12B)]
           │
           ▼
localStorage (Stores ONLY ciphertext + IV + Salt as base64)
           │
           ▼ (When Querying)
Decrypted into private React state → Injected into ephemeral headers (X-OpenRouter-Key / X-Gemini-Key)
```

### B. Human-in-the-Loop (HITL) Execution Governance

The platform prevents autonomous agent overreach through three selectable operational modes:

1. **`Strict HITL Mode`**: Every tool invocation (read or write) is halted until an operator clicks **Approve & Run**.
2. **`Safe Auto Mode` (Default)**: Low-risk local read-only tools execute automatically. File writes, destructive operations, and external web requests require manual confirmation.
3. **`Full Auto Mode`**: Autonomous execution for trusted workflows.

When an operator clicks **Reject**, the tool returns an explicit error to the agent model:
```
Operation rejected by human operator. Please plan an alternative solution or explain why this action was needed.
```
This forces the agent to acknowledge operator intent and find an alternative path without breaking the conversation session.

### C. Frontend React Security Best Practices
- **XSS Mitigation**: Content rendering is handled through safe React text-node parsing without using `dangerouslySetInnerHTML`.
- **Target Sanitization**: External links enforce `rel="noopener noreferrer"` and `target="_blank"` attributes to prevent tab-nabbing.
- **Isolated Storage Scope**: Storage keys use namespaced identifiers (`omni_vault_v1_aes_gcm`) bound strictly to the application origin.

### D. Backend API Security
- **Strict Schema Validation**: All endpoints validate request structures using Pydantic models.
- **Safe Database Interactions**: ChromaDB client interactions handle collection resets and deletion with explicit verification.
- **Workspace-Bounded File Access**: Agent read/create/save tools reject absolute paths and resolved paths outside the workspace. Creation refuses to overwrite an existing file; replacement uses the approval policy in Strict and Safe modes.
- **Tool Approval Policies**: Strict gates all calls; Safe gates non-read-only and external-network actions; Full Auto skips approval while preserving the workspace file boundary.
- **CORS Configuration**: Restricts methods and headers while facilitating local development.

---

## 5. API Reference Summary

### Health & Diagnostics
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Basic and detailed system health check |
| `GET` | `/api/health` | Component diagnostics (ChromaDB, models, RAM, CPU) |
| `GET` | `/api/health/live` | Liveness probe for container orchestration |
| `GET` | `/api/health/ready` | Readiness probe verifying vector database readiness |

### Agent & Chat
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/chat/stream` | Server-Sent Events (SSE) streaming tokens, tool calls, and results |
| `POST` | `/api/chat/tool-gates/{gate_id}/decision` | Approves or rejects a paused tool call |
| `POST` | `/api/chat/files` | Temporarily embeds PDF, Markdown, and JSON uploads for a chat session |
| `POST` | `/api/chat/files/remove` | Removes one uploaded file from the temporary chat index |
| `POST` | `/api/chat/files/clear` | Clears temporary uploaded-file context for a chat session |
| `POST` | `/api/chat/export/pdf` | Renders selected conversation messages as a downloadable PDF |
| `GET` | `/api/chat/history` | Fetches session interaction history |
| `POST` | `/api/chat/clear` | Clears conversation state |

### Model Management
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/models` | Lists available LLM engines and their configuration status |
| `POST` | `/api/models/select` | Switches active model engine (`openrouter/free`, `gemini-3.6-flash`, etc.) |

### Knowledge Base & RAG
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/knowledge/collections` | Lists ChromaDB collections and document counts |
| `POST` | `/api/knowledge/search` | Performs vector similarity search in a collection |
| `POST` | `/api/knowledge/upload` | Ingests `.pdf`, `.txt`, or `.md` files into vector embeddings |
| `DELETE`| `/api/knowledge/collections/{name}` | Deletes a ChromaDB collection |

### Governance & System
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/gates/pending` | Fetches execution hooks requiring approval (e.g. Gate #409) |
| `POST` | `/api/gates/{id}/decision` | Submits operator decision (`approve`, `reject`, `modify`) |
| `GET` | `/api/planner/plan` | Returns the current multi-step reasoning DAG |
| `POST` | `/api/planner/steer` | Injects human steering directives into active memory |
| `GET` | `/api/system/stats` | Live machine and agent telemetry (CPU, GPU, TPS, latency) |

---

## 6. How to Run & Verify

### Running the Full Application (Backend + Frontend)
The FastAPI backend serves the production React build directly on port `8000`:
```bash
# From workspace root
uv run uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Open **`http://127.0.0.1:8000/`** in your browser.

### Running Frontend in Development Mode (with Hot Reloading)
```bash
cd web/frontend
npm run dev
```
Open **`http://localhost:3000/`** (automatically proxies `/api` and `/health` requests to `http://127.0.0.1:8000`).

### Running the Health Check Diagnostic
```bash
curl -s http://127.0.0.1:8000/api/health
```
Example Output:
```json
{
  "status": "healthy",
  "service": "omni-cli-agent-backend",
  "version": "1.0.0",
  "components": {
    "chromadb": { "status": "connected", "collections_count": 6 },
    "model_providers": {
      "openrouter": { "configured": true },
      "gemini": { "configured": true },
      "ollama": { "configured": true }
    },
    "system": { "platform": "win32", "python_version": "3.14.6" }
  }
}
```
