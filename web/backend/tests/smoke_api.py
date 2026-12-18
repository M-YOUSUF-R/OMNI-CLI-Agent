"""Minimal API smoke test (no extra dependencies).

Run from the project root:
    .venv\\Scripts\\python.exe web/backend/tests/smoke_api.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from web.backend.main import app  # noqa: E402
from web.backend.services.agent_service import (  # noqa: E402
    agent_manager,
    requires_tool_approval,
)
from web.backend.services.workspace_tools import _resolve_workspace_path  # noqa: E402


def main() -> None:
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/models").status_code == 200
    assert client.get("/api/models/active").status_code == 200
    assert client.get("/api/planner/plan").status_code == 200
    assert client.get("/api/system/stats").status_code == 200
    assert client.get("/api").status_code == 200

    # Validation paths
    assert client.post("/api/chat/stream", json={"query": ""}).status_code == 400
    assert client.post(
        "/api/knowledge/search",
        json={"query": "x", "collection_name": "__missing__"},
    ).status_code == 400
    assert client.post("/api/gates/409/decision", json={"decision": "nuke"}).status_code == 400

    # RAG query limits are clamped instead of raising
    assert client.post(
        "/api/knowledge/search",
        json={"query": "x", "collection_name": "__missing__", "limit": -5},
    ).status_code == 400

    # Markdown -> PDF chat export
    pdf_response = client.post(
        "/api/chat/export/pdf",
        json={
            "markdown": (
                "# OMNI Chat\n\n## You\n\nHello **world**\n\n"
                "```python\nprint(1)\n```\n\n"
                "| a | b |\n|---|---|\n| 1 | 2 |\n"
            )
        },
    )
    assert pdf_response.status_code == 200, pdf_response.text
    assert pdf_response.headers["content-type"].startswith("application/pdf")
    assert pdf_response.content.startswith(b"%PDF-")
    assert client.post("/api/chat/export/pdf", json={}).status_code == 400

    # Chat memory import / clear
    memory_session = "99999999-9999-9999-9999-999999999998"
    memory_response = client.post(
        "/api/chat/memory/import",
        json={
            "session_id": memory_session,
            "messages": [
                {"role": "user", "content": "remember this"},
                {"role": "assistant", "content": "noted"},
            ],
        },
    )
    assert memory_response.status_code == 200, memory_response.text
    assert memory_response.json()["messages_imported"] == 2
    assert memory_session in agent_manager.pending_imports
    assert client.delete(f"/api/chat/memory/{memory_session}").status_code == 200
    assert memory_session not in agent_manager.pending_imports
    assert client.post(
        "/api/chat/memory/import",
        json={"session_id": "not-a-uuid", "messages": []},
    ).status_code == 400

    # CORS stays local by default
    allowed = client.options(
        "/api/chat/stream",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    blocked = client.options(
        "/api/chat/stream",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert blocked.status_code == 400
    assert "access-control-allow-origin" not in blocked.headers

    # Host header protection (DNS rebinding)
    assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 400

    # Workspace tools cannot reach secrets or virtualenvs
    for blocked_path in (".env", ".git/config", ".venv/pyvenv.cfg"):
        try:
            _resolve_workspace_path(blocked_path)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected {blocked_path} to be blocked")
    assert _resolve_workspace_path("README.md").name == "README.md"

    # Full Auto never bypasses critical-risk approvals
    assert requires_tool_approval("auto", "deleteKnowledgeAllCollection")

    print("backend smoke OK")


if __name__ == "__main__":
    main()
