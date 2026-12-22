"""
Backend Service for OMNI CLI Agent
Health Check, Agent Orchestration, Model Switching, Knowledge Base, and HITL Approvals
"""
import os
import sys
import time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from dotenv import load_dotenv

# Ensure the project root is in path so we can import modules
backend_dir = os.path.dirname(os.path.abspath(__file__))
web_dir = os.path.dirname(backend_dir)
project_root = os.path.dirname(web_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

load_dotenv(os.path.join(project_root, ".env"))

from web.backend.routers import health, models, chat, knowledge, basic_mode, gates, planner, system

app = FastAPI(
    title="OMNI CLI Agent API",
    description="Autonomous Agent Intelligence & HITL Governance Platform API",
    version="1.0.0"
)

# CORS: restrict to the local UI by default instead of exposing the unauthenticated
# API to every website. Extra origins can be added with OMNI_CORS_ORIGINS (comma separated).
default_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
cors_origins = [
    origin.strip()
    for origin in os.getenv("OMNI_CORS_ORIGINS", ",".join(default_origins)).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Reject requests whose Host header is not local. This blocks DNS-rebinding
# pages from driving the API through the user's browser. "testserver" is the
# host used by FastAPI's TestClient. Extend with OMNI_ALLOWED_HOSTS if needed.
allowed_hosts = [
    host.strip()
    for host in os.getenv("OMNI_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
    if host.strip()
]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

# Register routers
app.include_router(health.router)
app.include_router(models.router)
app.include_router(chat.router)
app.include_router(knowledge.router)
app.include_router(basic_mode.router)
app.include_router(gates.router)
app.include_router(planner.router)
app.include_router(system.router)

frontend_path = os.path.join(web_dir, "frontend")

@app.get("/api")
def api_root():
    return {
        "service": "OMNI CLI Agent API",
        "version": "1.0.0",
        "health": "/health",
        "api_health": "/api/health",
        "docs": "/docs",
        "endpoints": {
            "health": ["/health", "/api/health", "/api/health/live", "/api/health/ready"],
            "models": ["/api/models", "/api/models/active", "/api/models/select"],
            "chat": ["/api/chat/stream", "/api/chat/files", "/api/chat/files/remove", "/api/chat/files/clear", "/api/chat/tool-gates/{gate_id}/decision", "/api/chat/export/pdf", "/api/chat/history", "/api/chat/clear"],
            "knowledge": ["/api/knowledge/collections", "/api/knowledge/search", "/api/knowledge/upload"],
            "basic": ["/api/basic/info", "/api/basic/qna", "/api/basic/search"],
            "gates": ["/api/gates/pending", "/api/gates/{gate_id}/decision", "/api/gates/history"],
            "planner": ["/api/planner/plan", "/api/planner/steer"],
            "system": ["/api/system/stats"]
        }
    }

# Serve React frontend build (dist) or fallback
frontend_dist = os.path.join(frontend_path, "dist")
if os.path.exists(frontend_dist):
    assets_path = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_path):
        app.mount("/assets", StaticFiles(directory=assets_path), name="assets")
    
    @app.get("/")
    def serve_frontend_index():
        dist_index = os.path.join(frontend_dist, "index.html")
        if os.path.exists(dist_index):
            return FileResponse(dist_index)
        return api_root()
elif os.path.exists(frontend_path):
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")

    @app.get("/")
    def serve_frontend_index():
        index_file = os.path.join(frontend_path, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file)
        return api_root()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web.backend.main:app", host="127.0.0.1", port=8000, reload=True)
