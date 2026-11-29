"""Explicitly unavailable scaffold; never report an empty twin inventory as success."""
from fastapi import FastAPI, HTTPException

app = FastAPI(title="TSM twin-service", version="0.1.1")


def _unavailable(capability: str) -> None:
    raise HTTPException(
        status_code=503,
        detail={
            "code": "SERVICE_NOT_IMPLEMENTED",
            "service": "twin-service",
            "capability": capability,
            "status": "not_ready",
            "message": "Twin persistence, spatial versioning, lineage, and authorization are not configured.",
        },
    )


@app.get("/health")
def health():
    _unavailable("readiness")


@app.get("/api/twins")
def list_twins():
    _unavailable("twin_inventory")
