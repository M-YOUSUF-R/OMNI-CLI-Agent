from fastapi import APIRouter, Response, status
import time
import os
import sys
import psutil
from typing import Dict, Any
from web.backend.services.chroma_client import DB_PATH, get_chroma_client
from cli.utils.create_rag import weaviateClient

router = APIRouter(tags=["Health & Diagnostics"])
START_TIME = time.time()

def check_weaviate() -> Dict[str, Any]:
    try:
        client = weaviateClient()
        return {
            "status": "connected" if client.is_ready() else "degraded",
            "collections": list(client.collections.list_all()),
        }
    except Exception as e:
        return {
            "status": "degraded",
            "error": str(e)
        }

def check_chroma() -> Dict[str, Any]:
    try:
        client = get_chroma_client()
        collections = client.list_collections()
        col_names = [c.name for c in collections]
        return {
            "status": "connected",
            "path": str(DB_PATH),
            "collections_count": len(col_names),
            "collections": col_names
        }
    except Exception as e:
        return {
            "status": "degraded",
            "error": str(e)
        }

def check_models_configuration() -> Dict[str, Any]:
    return {
        "openrouter": {
            "configured": bool(os.getenv("OPEN_ROUTE_API_KEY")),
            "default_model": "openrouter/free"
        },
        "gemini": {
            "configured": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),
            "default_model": "gemini-3.6-flash"
        },
        "freeai": {
            "configured": bool(os.getenv("FREEAI_API_KEY")),
            "default_model": "auto/coding:free"
        }
    }

def get_system_metrics() -> Dict[str, Any]:
    vm = psutil.virtual_memory()
    return {
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory_percent": vm.percent,
        "memory_available_mb": round(vm.available / (1024 * 1024), 2),
        "platform": sys.platform,
        "python_version": sys.version.split()[0]
    }

@router.get("/health", summary="Basic and detailed health check")
@router.get("/api/health", summary="API health status and component diagnostics")
def get_health_status():
    uptime_seconds = round(time.time() - START_TIME, 2)
    chroma_info = check_chroma()
    weaviate_info = check_weaviate()
    models_info = check_models_configuration()
    system_metrics = get_system_metrics()

    is_healthy = weaviate_info["status"] == "connected"
    overall_status = "healthy" if is_healthy else "degraded"

    return {
        "status": overall_status,
        "service": "omni-cli-agent-backend",
        "version": "1.0.0",
        "timestamp": time.time(),
        "uptime_seconds": uptime_seconds,
        "components": {
            "weaviate": weaviate_info,
            "temporary_files_backend": os.getenv("TEMP_FILE_BACKEND", "weaviate").strip().lower(),
            "chromadb": chroma_info,
            "model_providers": models_info,
            "system": system_metrics
        }
    }

@router.get("/api/health/live", summary="Kubernetes / Docker Liveness probe")
def liveness_probe():
    return {"status": "alive", "timestamp": time.time()}

@router.get("/api/health/ready", summary="Kubernetes / Docker Readiness probe")
def readiness_probe(response: Response):
    weaviate_info = check_weaviate()
    if weaviate_info["status"] == "connected":
        return {"status": "ready", "timestamp": time.time()}
    else:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": weaviate_info.get("error", "Weaviate unavailable")}
