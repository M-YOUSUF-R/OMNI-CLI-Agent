# Deploying OMNI to Vercel (Docker / Container Runtime)

Vercel can build a root `Dockerfile` and run it as a **Vercel Function** with the
**Container Runtime** (Beta). This is the path for a Docker project like this one:
Vercel builds an OCI image, pushes it to the Vercel Container Registry (VCR), and
routes HTTP traffic to it.

> Vercel **Daemons** are for background workers and do not accept inbound
> traffic, so they cannot host this web server. Use the Container Runtime.

---

## Prerequisites

- Vercel CLI installed and logged in (`vercel whoami`).
- A root `Dockerfile` (this repo has one).
- A `.dockerignore` (this repo has one) so `.env`, `.venv`, `node_modules`,
  `chroma_db`, and the GTK runtime are not baked into the image.

## Deploy

```bash
# 1. Link this directory to a Vercel project (creates one if needed)
vercel link

# 2. Make sure Vercel uses the Container preset for the root Dockerfile
vercel project update --framework container --yes

# 3. The container listens on 8000; tell Vercel to route there.
#    (Or change the Dockerfile to listen on 80.)
vercel env add PORT production
#   value: 8000

# 4. Add provider keys as Vercel environment variables (never commit them)
vercel env add OPEN_ROUTE_API_KEY production
vercel env add GEMINI_API_KEY production
vercel env add FREEAI_API_KEY production

# 5. Deploy
vercel deploy --prod --verify-path /api/health
```

`vercel deploy --prod` prints the deployment URL. Use `vercel logs <url>` if the
health check fails. `vercel project update --framework container` is only needed
when Vercel detects another framework; a root Dockerfile is otherwise detected
automatically.

For a custom domain, add it with `vercel domains` / `vercel alias` and include it
in `OMNI_ALLOWED_HOSTS` (the Dockerfile already allows `*.vercel.app`).

---

## What works, and what does not

Vercel Functions are ephemeral and scale horizontally. This app was designed as a
stateful local service, so expect these limits:

| Feature | On Vercel |
| :--- | :--- |
| Chat with a cloud model (OpenRouter/Gemini/FreeAI) | Works (SSE supported; set `maxDuration` for long agent runs) |
| PDF export (WeasyPrint) | Works if the image includes Pango/GTK libraries (the Dockerfile installs them) |
| Frontend UI | Works, served by FastAPI from `web/frontend/dist` |
| `chroma_db/` knowledge base | **Ephemeral.** Writes live per instance and disappear on redeploy/scale-in. Use Vercel Blob or an external vector DB for persistence |
| Workspace file tools | **Ephemeral.** Files are not durable and may fail if the filesystem is read-only |
| In-memory chat memory (`InMemorySaver`) | **Per instance.** Multiple instances mean memory can be lost between requests. Use a shared checkpointer (Postgres/SQLite on durable storage) |
| Temporary file uploads (Ollama embeddings) | **Requires a reachable Ollama.** There is no local Ollama in a Vercel Function; set `OLLAMA_HOST` to a remote server |
| HITL approvals | Works within one instance; gate state is in-process |

If you need the full stateful behavior, run the same Docker image on a Docker
host (Render, Railway, Fly.io, a VPS) instead, or use Vercel **Services** to host
the static frontend and a Python backend that talks to external storage.

---

## Useful commands

```bash
vercel deploy --prod            # deploy
vercel logs <deployment-url>    # runtime logs
vercel inspect <deployment>     # deployment details
vercel env ls                  # list environment variables
vercel vcr ls                  # container registry repositories
```

## Local container check

```bash
docker build -t omni-web .
docker run --rm -p 8000:8000 --env-file .env omni-web
# open http://127.0.0.1:8000
```
