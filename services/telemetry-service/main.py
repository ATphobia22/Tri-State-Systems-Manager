"""Explicitly unavailable scaffold; USGS/NOAA adapters remain the live telemetry path."""
from fastapi import FastAPI, HTTPException

app = FastAPI(title="TSM telemetry-service", version="0.1.1")


def _unavailable(capability: str) -> None:
    raise HTTPException(
        status_code=503,
        detail={
            "code": "SERVICE_NOT_IMPLEMENTED",
            "service": "telemetry-service",
            "capability": capability,
            "status": "not_ready",
            "message": "No independent telemetry provider, persistence, freshness policy, or authorization is configured. Use the existing USGS/NOAA adapters.",
        },
    )


@app.get("/health")
def health():
    _unavailable("readiness")


@app.get("/api/telemetry")
def telemetry():
    _unavailable("telemetry_stream")
