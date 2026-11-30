"""Explicitly unavailable scaffold; never report an empty asset inventory as success."""
from fastapi import FastAPI, HTTPException

app = FastAPI(title="TSM asset-service", version="0.1.1")


def _unavailable(capability: str) -> None:
    raise HTTPException(
        status_code=503,
        detail={
            "code": "SERVICE_NOT_IMPLEMENTED",
            "service": "asset-service",
            "capability": capability,
            "status": "not_ready",
            "message": "Asset persistence, provenance, authorization, and storage integration are not configured.",
        },
    )


@app.get("/health")
def health():
    _unavailable("readiness")


@app.get("/api/assets")
def list_assets():
    _unavailable("asset_inventory")
