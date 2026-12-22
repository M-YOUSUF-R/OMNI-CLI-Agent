from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

from web.backend.services.knowledge_rules import knowledge_rules
from web.backend.services.predefined_kb import predefined_kb

router = APIRouter(prefix="/api/basic", tags=["Basic Mode & Predefined Knowledgebase"])


class BasicSearchRequest(BaseModel):
    query: str
    limit: int = Field(default=5, ge=1, le=20)


class FactCreateRequest(BaseModel):
    predicate: str = Field(..., min_length=1, max_length=64)
    args: List[str] = Field(..., min_length=1, max_length=4)
    session_id: str = Field(..., min_length=1, max_length=128)
    note: Optional[str] = Field(default=None, max_length=240)


class RuleAtomModel(BaseModel):
    predicate: str
    args: List[str]


class RuleCreateRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    conditions: List[RuleAtomModel] = Field(..., min_length=1, max_length=6)
    negated: List[RuleAtomModel] = Field(default_factory=list, max_length=4)
    conclusion: RuleAtomModel
    session_id: str = Field(..., min_length=1, max_length=128)


class InferRequest(BaseModel):
    predicate: str
    args: List[str]
    session_id: Optional[str] = None


@router.get("/info", summary="Get predefined knowledgebase metadata and categories")
def get_basic_info():
    return predefined_kb.info()


@router.get("/qna", summary="Browse predefined Q&A entries")
def list_basic_qna(category: Optional[str] = None, limit: int = 25, offset: int = 0):
    return predefined_kb.list_qna(category=category, limit=limit, offset=offset)


@router.get("/parse", summary="Inspect basic query parsing and weighted signals")
def parse_basic_query(query: str = Query(..., min_length=1)):
    return predefined_kb.parse(query)


@router.post("/search", summary="Rank predefined Q&A matches for a query")
def search_basic_qna(req: BasicSearchRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    return predefined_kb.search(req.query, limit=req.limit)


@router.get("/facts", summary="List symbolic facts (base, learned, and forward-chained derived)")
def list_basic_facts(
    session_id: Optional[str] = None,
    entity: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = 100,
):
    return {
        "stats": knowledge_rules.stats(session_id=session_id),
        "facts": knowledge_rules.list_facts(
            session_id=session_id, entity=entity, source=source, limit=limit
        ),
    }


@router.post("/facts", summary="Teach a new session-scoped fact and run forward chaining")
def add_basic_fact(req: FactCreateRequest):
    if any(not a.strip() for a in req.args):
        raise HTTPException(status_code=400, detail="Fact arguments cannot be empty")
    return knowledge_rules.learn_fact(
        req.predicate, req.args, session_id=req.session_id, note=req.note
    )


@router.delete("/facts", summary="Clear session-scoped learned facts and rules")
def clear_basic_session_knowledge(session_id: str = Query(..., min_length=1)):
    knowledge_rules.clear_session(session_id)
    return {"status": "cleared", "session_id": session_id, "stats": knowledge_rules.stats(session_id)}


@router.get("/rules", summary="List IF-THEN inference rules")
def list_basic_rules(session_id: Optional[str] = None):
    return {
        "stats": knowledge_rules.stats(session_id=session_id),
        "rules": knowledge_rules.list_rules(session_id=session_id),
    }


@router.post("/rules", summary="Teach a new session-scoped IF-THEN rule")
def add_basic_rule(req: RuleCreateRequest) -> Dict[str, Any]:
    return knowledge_rules.learn_rule(
        [c.model_dump() for c in req.conditions],
        req.conclusion.model_dump(),
        negated=[n.model_dump() for n in req.negated],
        session_id=req.session_id,
        name=req.name,
    )


@router.post("/infer", summary="Verify a symbolic fact using forward/backward chaining")
def infer_basic_fact(req: InferRequest):
    if not req.predicate.strip() or not req.args:
        raise HTTPException(status_code=400, detail="Predicate and args are required")
    return knowledge_rules.infer(req.predicate, req.args, session_id=req.session_id)
