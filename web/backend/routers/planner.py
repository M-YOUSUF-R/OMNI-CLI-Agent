from fastapi import APIRouter
from pydantic import BaseModel
from threading import Lock
from typing import List, Dict, Any, Optional

router = APIRouter(prefix="/api/planner", tags=["Planner & Steer"])
plan_lock = Lock()

# Multi-step plan representation
active_plan = {
    "plan_id": "plan_prod_mitigate_429",
    "goal": "Mitigate HTTP 429 rate-limiting cascade on ingress cluster k8s-prod/payment-gw",
    "auto_steer": True,
    "current_step_index": 3,
    "steps": [
        {
            "id": 1,
            "title": "Ingress Telemetry Anomaly Analysis",
            "description": "Analyze Prometheus ingress connection counts and correlate 429 status spikes.",
            "status": "completed",
            "tool": "telemetry.query",
            "output": "Spike detected: 429s reached 14% on gw-edge-us-east-1a."
        },
        {
            "id": 2,
            "title": "Query Local Knowledge Base (RAG)",
            "description": "Retrieve incident playbook for upstream payment gateway connection exhaustion.",
            "status": "completed",
            "tool": "searchKnowledgeBase",
            "output": "Playbook PB-89: Recommended keepalive pool increase from 32 to 128."
        },
        {
            "id": 3,
            "title": "Web Search & Verify Upstream Timeout Semantics",
            "description": "Cross-reference nginx keepalive_requests best practices for high-concurrency microservices.",
            "status": "completed",
            "tool": "generalSearch",
            "output": "Verified: keepalive_requests 10000 + keepalive_time 1h prevents thundering herd."
        },
        {
            "id": 4,
            "title": "Trigger HITL Gate #409 for Live Proxy Mutation",
            "description": "Submit hotfix script with rollback insurance for operator verification.",
            "status": "in_progress",
            "tool": "gate.intercept",
            "output": "Awaiting human operator approval on Gate #409."
        },
        {
            "id": 5,
            "title": "Canary Rollout & Live Endpoint Health Verification",
            "description": "Deploy to canary node 10.244.12.89 and verify TLS handshake latency < 20ms.",
            "status": "pending",
            "tool": "bash.execute_script",
            "output": None
        },
        {
            "id": 6,
            "title": "Complete Rolling Ingress Pool Update & Notify Slack",
            "description": "Apply configuration across all active ingress nodes and post incident resolution note.",
            "status": "pending",
            "tool": "slack.post_message",
            "output": None
        }
    ]
}

class SteerRequest(BaseModel):
    instruction: str
    auto_steer: Optional[bool] = None

@router.get("/plan", summary="Get current multi-step reasoning plan")
def get_plan() -> Dict[str, Any]:
    return active_plan

@router.post("/steer", summary="Steer agent execution by injecting instructions or toggling auto-steer")
def steer_agent(req: SteerRequest):
    with plan_lock:
        if req.auto_steer is not None:
            active_plan["auto_steer"] = req.auto_steer

        # Add steering directive
        if req.instruction.strip():
            new_step_id = len(active_plan["steps"]) + 1
            active_plan["steps"].insert(active_plan["current_step_index"] + 1, {
                "id": new_step_id,
                "title": f"Steer Directive: {req.instruction[:40]}...",
                "description": req.instruction,
                "status": "in_progress",
                "tool": "steer.override",
                "output": "Human steering directive prioritized."
            })

        return {
            "status": "steered",
            "auto_steer": active_plan["auto_steer"],
            "plan": active_plan
        }
