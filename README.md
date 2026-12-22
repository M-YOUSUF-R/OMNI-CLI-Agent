# Open Agents / OMNI

OMNI is a terminal-based AI assistant built with Python, LangChain and local vector search. It helps you to query the web, search your local document knowledge base, summarize findings, and export notes to Markdown or PDF.

## Screenshot

![OMNI interface preview](assets/omni-interface.png)

## Key Features

- AI chat workflow with tool-first reasoning
- OpenRouter cloud model support
- Local Ollama model support
- Web search using DuckDuckGo
- Web page text extraction for source-backed research
- Local knowledge base using ChromaDB and embeddings
- Document ingestion from external resources
- Markdown export and PDF conversion
- Interactive terminal interface with Rich styling

## Tech Stack

- Python
- LangChain 
- Ollama
- OpenRouter / OpenAI-compatible APIs
- ChromaDB
- DuckDuckGo Search
- Trafilatura
- Rich terminal UI
- WeasyPrint

## Project Structure

- `cli/main.py` – terminal app entry point and interactive loop
- `cli/agent.py` – model creation and agent builder logic
- `cli/utils/general_search.py` – web search tool
- `cli/utils/open_links.py` – article/text extraction tool
- `cli/utils/create_rag.py` – Weaviate Cloud knowledge base creation and search
- `cli/utils/write_file.py` – Markdown and PDF export tools
- `web/frontend/` – React + Vite web interface
- `web/backend/` – FastAPI backend that serves the web interface
- `chroma_db/` – persistent local vector database storage
- `GTK3-Runtime Win64/` – bundled GTK runtime used for Windows compatibility

## How It Works

1. The app starts an interactive chat session in the terminal.
2. The agent chooses tools based on the user query.
3. It searches the local vector database first when a relevant collection exists.
4. If needed, it runs a web search and extracts content from matching pages.
5. It answers with cited reasoning and can save the results to files.

## Commands

The app exposes these terminal commands:

- `/upload` – create or refresh a local knowledge base from a source document
- `/model` – switch between OpenRouter and Ollama
- `/clear` – clear the terminal interface
- `/exit` – exit the session

## Quick Start

### 1. Install dependencies

Use the project configuration in `pyproject.toml` and the pinned `uv.lock`:

```bash
uv sync
```

If `uv` is not on your PATH yet, install it once:

```powershell
powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Alternatively, with pip in an activated environment:

```bash
pip install -r requirements.txt
```

If you want to use the local Ollama model, make sure Ollama is installed and the model is available:

```bash
ollama pull llama3.1:latest
```

### 2. Configure your environment

Create a `.env` file in the project root with the keys for the providers you use:

```env
OPEN_ROUTE_API_KEY=your_key_here
GEMINI_API_KEY=your_key_here
FREEAI_API_KEY=your_key_here
```

FreeAI uses the OpenAI-compatible endpoint `https://www.freeai.com/api/v1` with the `auto/coding:free` model; it is available from the CLI `/model` menu.

### 3. Run the app

CLI version:

```bash
uv run cli/main.py
```

Web version (serves the built frontend on `http://127.0.0.1:8000`):

```bash
uv run uvicorn web.backend.main:app --host 127.0.0.1 --port 8000 --reload
```

For frontend hot reloading:

```bash
cd web/frontend
npm run dev
```

### 4. Use the assistant

Example prompt:

```text
Summarize the key ideas from my uploaded documents.
```

or

```text
Research the latest developments in AI agents and tell me the most important trends.
```

## Supported Usage Patterns

- Research and summarize web content
- Ground answers in locally uploaded documents
- Save notes as Markdown files
- Convert Markdown notes to PDF
- Manage multiple Chroma collections for different domains

## Notes

- The project is optimized for Windows execution in this repository, including the bundled GTK runtime used by some export tools.
- Local knowledge base features depend on the `chroma_db` directory being available and writable.
- The app purposely prefers local retrieval before external web search when it can answer from indexed documents.

## License

This project is currently provided as a local research/demo project without a formal license file. If you plan to redistribute it, add a license before publication.
