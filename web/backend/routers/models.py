from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any
from web.backend.services.agent_service import agent_manager

router = APIRouter(prefix="/api/models", tags=["Models"])

class ModelSelectRequest(BaseModel):
    model_id: str

@router.get("", summary="Get all available LLM models")
def list_models() -> List[Dict[str, Any]]:
    return agent_manager.get_models_info()

@router.get("/active", summary="Get currently active model")
def get_active_model() -> Dict[str, Any]:
    return {
        "active_model_id": agent_manager.current_model_id,
        "models": agent_manager.get_models_info()
    }

@router.post("/select", summary="Change active LLM model")
def select_model(req: ModelSelectRequest) -> Dict[str, Any]:
    try:
        return agent_manager.set_model(req.model_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
