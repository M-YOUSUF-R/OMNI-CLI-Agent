from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import time

router = APIRouter(prefix="/api/gates", tags=["HITL Governance & Tool Approvals"])

# Initial state loaded from Task.md specification
pending_gates = {
    409: {
        "gate_id": 409,
        "title": "GATE #409: Intercepted Execution Hook",
        "risk": "Medium",
        "policy": "HITL-Ingress-Guard",
        "description": "Target mutation involves live proxy endpoints and active canary DNS records.",
        "tool_action": "bash.execute_script",
        "command": "scripts/deploy_hotfix.sh --stage=canary --verify-dns=true",
        "agent_rationale": "Telemetry detected rate-limit 429 spike on ingress node gw-edge-us-east-1a. Adjusting upstream keepalive pool from 32 to 128 connections and expanding retry timeouts prior to rolling node swap.",
        "target_host": "10.244.12.89",
        "signed_by": "agent-r1:canary-bot-98",
        "sandbox": "chroot-ns04",
        "session_id": "sess_990142_af",
        "auto_hold_seconds": 162,
        "file_path": "configs/nginx/ingress.conf",
        "diff_summary": {"added": 4, "removed": 2},
        "diff_lines": {
            "current": [
                {"line": 42, "text": "upstream backend_payment_pool {", "type": "context"},
                {"line": 43, "text": "  least_conn;", "type": "context"},
                {"line": 44, "text": "  keepalive 32;", "type": "removed"},
                {"line": 45, "text": "  proxy_timeout 15s;", "type": "removed"},
                {"line": 46, "text": "  server 10.244.12.89:8080 max_fails=3;", "type": "context"},
                {"line": 47, "text": "  server 10.244.12.90:8080 backup;", "type": "context"},
                {"line": 48, "text": "}", "type": "context"},
                {"line": 49, "text": "location /v2/checkout/ {", "type": "context"}
            ],
            "proposed": [
                {"line": 42, "text": "upstream backend_payment_pool {", "type": "context"},
                {"line": 43, "text": "  least_conn;", "type": "context"},
                {"line": 44, "text": "  keepalive 128;", "type": "added"},
                {"line": 45, "text": "  keepalive_requests 10000;", "type": "added"},
                {"line": 46, "text": "  keepalive_time 1h;", "type": "added"},
                {"line": 47, "text": "  proxy_timeout 45s;", "type": "added"},
                {"line": 48, "text": "  server 10.244.12.89:8080 max_fails=3;", "type": "context"},
                {"line": 49, "text": "  server 10.244.12.90:8080 backup;", "type": "context"}
            ]
        },
        "available_flags": ["--dry-run", "--verbose", "--require-manual-ack", "--rollback-on-5xx"],
        "injected_flags": [],
        "provenance": {
            "canary_token": "sig_valid_99b",
            "checksum": "sha256:49c0d2919aa3",
            "isolation_level": "gVisor Sandbox",
            "egress_policy": "Internal Mesh Only",
            "attestation_identity": "ephemeral-agent-key-id:3992",
            "status": "100% OK"
        }
    }
}

gate_history = [
    {
        "gate_id": 408,
        "action": "k8s.rollout_restart",
        "status": "OK",
        "time_ago": "4m ago",
        "operator": "Manual (user:devops)",
        "timestamp": time.time() - 240
    },
    {
        "gate_id": 407,
        "action": "fs.write_file",
        "status": "OK",
        "time_ago": "12m ago",
        "operator": "Auto-Steer bypass",
        "timestamp": time.time() - 720
    },
    {
        "gate_id": 406,
        "action": "redis.flushall",
        "status": "REJECTED",
        "time_ago": "34m ago",
        "operator": "Blocked by rule PROD-01",
        "timestamp": time.time() - 2040
    },
    {
        "gate_id": 405,
        "action": "dns.record_upsert",
        "status": "OK",
        "time_ago": "48m ago",
        "operator": "Manual (user:sre-lead)",
        "timestamp": time.time() - 2880
    }
]

ALLOWED_DECISIONS = {"approve", "reject", "modify"}

class DecisionRequest(BaseModel):
    decision: str  # "approve", "reject", "modify"
    injected_flags: Optional[List[str]] = []
    custom_patch: Optional[str] = None
    note: Optional[str] = None

@router.get("/pending", summary="Get pending execution gates requiring human approval")
def get_pending_gates():
    return list(pending_gates.values())

@router.get("/pending/{gate_id}", summary="Get detailed gate context by ID")
def get_gate_detail(gate_id: int):
    gate = pending_gates.get(gate_id)
    if not gate:
        raise HTTPException(status_code=404, detail=f"Gate #{gate_id} not found")
    return gate

@router.post("/{gate_id}/decision", summary="Submit operator decision (approve, reject, or modify)")
def submit_decision(gate_id: int, req: DecisionRequest):
    gate = pending_gates.get(gate_id)
    if not gate:
        raise HTTPException(status_code=404, detail=f"Gate #{gate_id} not found")
    if req.decision not in ALLOWED_DECISIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid decision '{req.decision}'. Expected one of: {sorted(ALLOWED_DECISIONS)}",
        )

    status_label = "OK" if req.decision == "approve" else ("REJECTED" if req.decision == "reject" else "MODIFIED")
    
    # Record in history
    gate_history.insert(0, {
        "gate_id": gate_id,
        "action": gate["tool_action"],
        "status": status_label,
        "time_ago": "just now",
        "operator": f"Manual (user:current_operator, flags={req.injected_flags})",
        "timestamp": time.time(),
        "custom_patch": req.custom_patch,
        "note": req.note
    })
    del gate_history[200:]

    return {
        "status": "success",
        "gate_id": gate_id,
        "decision": req.decision,
        "status_label": status_label,
        "message": f"Gate #{gate_id} decision '{req.decision.upper()}' committed to audit trail."
    }

@router.get("/history", summary="Get recent gate execution decisions audit trail")
def get_history() -> List[Dict[str, Any]]:
    return gate_history
