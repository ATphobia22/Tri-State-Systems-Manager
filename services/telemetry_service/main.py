from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import json
import logging
import math
import os
import re
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urlsplit

import httpx
import numpy as np
from fastapi import Depends, FastAPI, Header, HTTPException, Path as ApiPath, Query, Request, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

try:
    from turbovec import IdMapIndex
except ImportError:
    IdMapIndex = None  # type: ignore[assignment,misc]

class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in ("request_id", "method", "route", "status_code", "duration_ms", "gauge_id", "vector_id"):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, sort_keys=True, default=str)


logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
for _handler in logging.getLogger().handlers:
    _handler.setFormatter(JsonLogFormatter())

LOG = logging.getLogger("tsm.telemetry")
REQUEST_METRICS: dict[tuple[str, str, int], int] = defaultdict(int)
REQUEST_DURATION_SECONDS: dict[tuple[str, str], float] = defaultdict(float)
ROOT = Path(os.environ.get("TSM_REPO_ROOT", Path(__file__).resolve().parents[2]))
DATUM_SNAPSHOT = Path(os.environ.get(
    "TSM_DATUM_SNAPSHOT", ROOT / "data/geodesy/tristate-station-datums-verified.json"
))
DATUM_SHA_FILE = Path(os.environ.get(
    "TSM_DATUM_SHA_FILE", ROOT / "data/geodesy/tristate-station-datums-verified.json.sha256"
))
USGS_LATEST_URL = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items"
NOAA_GAUGE_URL = "https://api.water.noaa.gov/nwps/v1/gauges"
EXPECTED_GEOID = "GEOID18"
EXPECTED_VERTICAL_DATUM = "NAVD88"
EXPECTED_DIM = 1536
BIT_WIDTH = 4
INDEX_PATH = Path(os.environ.get("TSM_TELEMETRY_INDEX_PATH", "var/telemetry/telemetry.tvim"))
EMBEDDING_URL = os.environ.get("TSM_EMBEDDING_URL", "").strip()
EMBEDDING_MODEL = os.environ.get("TSM_EMBEDDING_MODEL", "").strip()
EMBEDDING_API_KEY = os.environ.get("TSM_EMBEDDING_API_KEY", "").strip()
EMBEDDING_CONFIG_SHA256 = (
    hashlib.sha256(f"{EMBEDDING_URL}|{EMBEDDING_MODEL}|l2-normalized".encode()).hexdigest()
    if EMBEDDING_URL and EMBEDDING_MODEL else None
)
DATABASE_URL = os.environ.get("TSM_DATABASE_URL", "").strip()
INGEST_TOKEN = os.environ.get("TSM_TELEMETRY_INGEST_TOKEN", "")
ADMIN_TOKEN = os.environ.get("TSM_TELEMETRY_ADMIN_TOKEN", "")
POLL_INTERVAL_SECONDS = int(os.environ.get("TSM_USGS_POLL_INTERVAL_SECONDS", "900"))
MAX_QUERY_K = 100
MAX_ALLOWLIST = 50000
MAX_UPSTREAM_BYTES = 4 * 1024 * 1024
SAFE_SQL_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

engine = None
SessionFactory: async_sessionmaker[AsyncSession] | None = None
vector_index: Any = None
index_lock = asyncio.Lock()
worker_task: asyncio.Task[None] | None = None
poll_task: asyncio.Task[None] | None = None
worker_stop = asyncio.Event()
http_client: httpx.AsyncClient | None = None
embedding_probe_state: dict[str, Any] = {"ready": False, "checked_at": 0.0, "error": None}
datum_snapshot: dict[str, Any] | None = None
datum_snapshot_sha256: str | None = None


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query_embedding: list[float] = Field(min_length=EXPECTED_DIM, max_length=EXPECTED_DIM)
    gauge_id: str | None = Field(default=None, pattern=r"^[0-9]{8}$")
    since: datetime | None = None
    until: datetime | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    spatial_layer: str | None = Field(default=None, pattern=r"^(idnr_floodways|parcels)$")
    k: int = Field(default=32, ge=1, le=MAX_QUERY_K)
    max_candidates: int = Field(default=MAX_ALLOWLIST, ge=1, le=MAX_ALLOWLIST)

    @field_validator("since", "until")
    @classmethod
    def require_aware_timestamps(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a timezone offset")
        return value


class IngestResponse(BaseModel):
    status: str
    gauge_id: str
    inserted: int
    rejected: int
    reason: str | None = None


class CalibrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sample_size: int = Field(default=1024, ge=1024, le=2048)


class TextSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=2048)
    gauge_id: str | None = Field(default=None, pattern=r"^[0-9]{8}$")
    since: datetime | None = None
    until: datetime | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    spatial_layer: str | None = Field(default=None, pattern=r"^(idnr_floodways|parcels)$")
    k: int = Field(default=32, ge=1, le=MAX_QUERY_K)
    max_candidates: int = Field(default=MAX_ALLOWLIST, ge=1, le=MAX_ALLOWLIST)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("query must contain non-whitespace characters")
        return normalized

    @field_validator("since", "until")
    @classmethod
    def require_aware_timestamps(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a timezone offset")
        return value


def extract_nwps_flood_categories(metadata: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        return {"observed": None, "forecast": None, "categories": None, "stage_units": None, "flow_units": None}
    flood = metadata.get("flood") if isinstance(metadata.get("flood"), dict) else {}
    raw_categories = flood.get("categories") if isinstance(flood.get("categories"), dict) else {}
    categories: dict[str, dict[str, float | None]] = {}
    for name in ("action", "minor", "moderate", "major"):
        raw = raw_categories.get(name)
        if not isinstance(raw, dict):
            continue
        values: dict[str, float | None] = {}
        for key in ("stage", "flow"):
            candidate = raw.get(key)
            if candidate is None:
                values[key] = None
                continue
            try:
                numeric = float(candidate)
            except (TypeError, ValueError):
                continue
            if math.isfinite(numeric):
                values[key] = numeric
        categories[name] = values
    return {
        "observed": metadata.get("ObservedFloodCategory"),
        "forecast": metadata.get("ForecastFloodCategory"),
        "categories": categories or None,
        "stage_units": flood.get("stageUnits"),
        "flow_units": flood.get("flowUnits"),
    }


def validate_vector_id(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0 or value > 2**63 - 1:
        raise ValueError("vector_id must be a positive PostgreSQL BIGINT")
    return value


def validate_station_gate(
    station: dict[str, Any] | None, snapshot_sha: str, geoid_model: str
) -> dict[str, Any]:
    valid = bool(
        station
        and re.fullmatch(r"[0-9a-f]{64}", snapshot_sha or "")
        and geoid_model == EXPECTED_GEOID
        and station.get("datum_status") == "VERIFIED_NAVD88"
        and station.get("usgs_vertical_datum") == EXPECTED_VERTICAL_DATUM
        and isinstance(station.get("verified_navd88_ft"), (int, float))
        and math.isfinite(float(station.get("verified_navd88_ft")))
    )
    return {
        "verified": valid,
        "status": "VERIFIED_NAVD88_STATION_REFERENCE" if valid else "BLOCKED_UNVERIFIED_DATUM",
        "vertical_datum": EXPECTED_VERTICAL_DATUM if valid else None,
        "geoid_model": EXPECTED_GEOID if valid else None,
        "snapshot_sha256": snapshot_sha if valid else None,
    }


def load_datum_snapshot() -> tuple[dict[str, Any], str]:
    if not DATUM_SNAPSHOT.is_file() or DATUM_SNAPSHOT.is_symlink():
        raise RuntimeError("verified station datum snapshot is missing or unsafe")
    if not DATUM_SHA_FILE.is_file() or DATUM_SHA_FILE.is_symlink():
        raise RuntimeError("station datum SHA-256 sidecar is required")
    raw = DATUM_SNAPSHOT.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    expected = DATUM_SHA_FILE.read_text(encoding="utf-8").strip().split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or actual != expected:
        raise RuntimeError("station datum snapshot SHA-256 mismatch")
    snapshot = json.loads(raw)
    stations = snapshot.get("stations")
    if (snapshot.get("station_count") != 13 or not isinstance(stations, list)
            or len(stations) != 13 or snapshot.get("geoid_model") != EXPECTED_GEOID):
        raise RuntimeError("station datum snapshot contract mismatch")
    station_ids = [item.get("site_no") for item in stations if isinstance(item, dict)]
    if (len(station_ids) != 13 or len(set(station_ids)) != 13
            or any(not isinstance(site_no, str) or not re.fullmatch(r"[0-9]{8}", site_no) for site_no in station_ids)):
        raise RuntimeError("station datum snapshot contains missing, invalid, or duplicate station IDs")
    if snapshot.get("vertical_datum_target") != EXPECTED_VERTICAL_DATUM:
        raise RuntimeError("station datum target mismatch")
    return snapshot, actual


def station_record(snapshot: dict[str, Any], gauge_id: str) -> dict[str, Any] | None:
    return next((s for s in snapshot.get("stations", []) if s.get("site_no") == gauge_id), None)


def assert_safe_index_path() -> None:
    for candidate in (INDEX_PATH, *INDEX_PATH.parents):
        if candidate.is_symlink():
            raise RuntimeError("TurboVec index path or one of its parent directories is a symlink")


def parse_usgs_payload(payload: dict[str, Any], gauge_id: str) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ValueError("USGS payload is not a FeatureCollection")
    if len(payload["features"]) > 200:
        raise ValueError("USGS response exceeds feature limit")
    found: dict[str, dict[str, Any]] = {}
    for feature in payload["features"]:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") or {}
        if not isinstance(props, dict) or props.get("monitoring_location_id") != f"USGS-{gauge_id}":
            continue
        code = str(props.get("parameter_code") or "")
        if code not in {"00060", "00065"}:
            continue
        try:
            value = float(props.get("value"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(value) or value == -999:
            continue
        raw_time = props.get("time")
        try:
            observed_at = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
        except ValueError:
            continue
        if observed_at.tzinfo is None:
            continue
        unit = str(props.get("unit_of_measure") or "")
        expected_unit = "ft" if code == "00065" else "ft3/s"
        if unit != expected_unit:
            continue
        approval = str(props.get("approval_status") or "").strip().lower()
        if approval not in {"approved", "provisional"}:
            continue
        quality = approval.upper()
        quality_code = 1 if approval == "approved" else 2
        qualifiers = props.get("qualifier") or []
        if isinstance(qualifiers, str):
            qualifiers = [qualifiers]
        if not isinstance(qualifiers, list) or any(not isinstance(q, str) for q in qualifiers):
            qualifiers = []
        row = {
            "site_no": gauge_id,
            "parameter_code": code,
            "value": value,
            "unit": unit,
            "observed_at": observed_at.astimezone(timezone.utc),
            "quality_status": quality,
            "quality_code": quality_code,
            "qualifiers": qualifiers,
            "approval_status": props.get("approval_status"),
            "upstream_last_modified": props.get("last_modified"),
        }
        prior = found.get(code)
        if prior is None or row["observed_at"] > prior["observed_at"]:
            found[code] = row
    return [found[key] for key in sorted(found)]


def build_observation_text(row: dict[str, Any]) -> str:
    label = "gage height" if row["parameter_code"] == "00065" else "discharge"
    datum = row.get("vertical_datum") or ("GAGE_DATUM" if row["parameter_code"] == "00065" else "NOT_APPLICABLE")
    warning = (
        "not a NAVD88 water-surface elevation"
        if row["parameter_code"] == "00065"
        else "discharge measurement; no vertical datum applies"
    )
    return (
        f"USGS gauge {row['site_no']} {label} {row['value']} {row['unit']} "
        f"observed {row['observed_at'].isoformat()} quality {row['quality_status']} code {row['quality_code']} "
        f"vertical reference {datum}; {warning}; datum gate "
        f"{row.get('datum_gate_status', 'UNVERIFIED')}; NOAA observed/forecast flood "
        f"categories {row.get('nwps_observed_category')}/{row.get('nwps_forecast_category')}; "
        f"thresholds {json.dumps(row.get('nwps_flood_categories') or {}, sort_keys=True)}."
    )


async def get_db() -> AsyncIterator[AsyncSession]:
    if SessionFactory is None:
        raise HTTPException(status_code=503, detail="database is not configured")
    async with SessionFactory() as session:
        yield session


async def require_ingest_authorization(
    authorization: str | None = Header(default=None),
) -> None:
    if not INGEST_TOKEN:
        raise HTTPException(status_code=503, detail="telemetry ingestion authorization is not configured")
    expected = "Bearer " + INGEST_TOKEN
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="invalid telemetry ingestion authorization")


async def require_admin_authorization(
    authorization: str | None = Header(default=None),
) -> None:
    if not ADMIN_TOKEN:
        raise HTTPException(status_code=503, detail="telemetry administration authorization is not configured")
    expected = "Bearer " + ADMIN_TOKEN
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="invalid telemetry administration authorization")


async def fetch_usgs_observations(gauge_id: str) -> dict[str, Any]:
    if http_client is None:
        raise RuntimeError("HTTP client is not initialized")
    response = await http_client.get(
        USGS_LATEST_URL,
        params={
            "f": "json",
            "monitoring_location_id": f"USGS-{gauge_id}",
            "parameter_code": "00060,00065",
            "limit": "20",
        },
    )
    response.raise_for_status()
    if len(response.content) > MAX_UPSTREAM_BYTES:
        raise ValueError("USGS response exceeds configured size limit")
    if response.url.host != "api.waterdata.usgs.gov":
        raise ValueError("unexpected USGS response host")
    return response.json()


async def fetch_noaa_gauge_metadata(gauge_id: str) -> dict[str, Any] | None:
    if http_client is None:
        return None
    snapshot_station = station_record(datum_snapshot or {}, gauge_id)
    lid = (snapshot_station or {}).get("nwps_lid")
    if not isinstance(lid, str) or not re.fullmatch(r"[A-Z0-9]{1,10}", lid):
        return None
    response = await http_client.get(f"{NOAA_GAUGE_URL}/{lid}")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    if len(response.content) > MAX_UPSTREAM_BYTES or response.url.host != "api.water.noaa.gov":
        raise ValueError("invalid NWPS response")
    data = response.json()
    if not isinstance(data, dict) or data.get("lid") != lid:
        raise ValueError("NWPS gauge metadata identity does not match the requested LID")
    if data.get("usgsId") and data.get("usgsId") != gauge_id:
        raise ValueError("NWPS gauge metadata references a different USGS station")
    return data


async def embed_text_batch(values: list[str]) -> np.ndarray:
    if not EMBEDDING_URL or not EMBEDDING_MODEL:
        raise RuntimeError("TSM_EMBEDDING_URL and TSM_EMBEDDING_MODEL are required")
    if http_client is None:
        raise RuntimeError("HTTP client is not initialized")
    if not values or len(values) > 64:
        raise ValueError("embedding batches must contain between 1 and 64 texts")
    headers = {"Authorization": f"Bearer {EMBEDDING_API_KEY}"} if EMBEDDING_API_KEY else {}
    response = await http_client.post(
        EMBEDDING_URL,
        json={"model": EMBEDDING_MODEL, "input": values},
        headers=headers,
    )
    response.raise_for_status()
    body = response.json()
    try:
        items = body["data"]
        if not isinstance(items, list) or len(items) != len(values):
            raise ValueError("embedding provider returned an unexpected item count")
        indices = [int(item["index"]) for item in items]
        if sorted(indices) != list(range(len(values))):
            raise ValueError("embedding response indices must be unique and contiguous")
        ordered = [item for _, item in sorted(zip(indices, items), key=lambda pair: pair[0])]
        vectors = np.asarray([item["embedding"] for item in ordered], dtype=np.float32)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError("embedding response must follow the OpenAI embeddings response shape") from exc
    if vectors.shape != (len(values), EXPECTED_DIM) or not np.isfinite(vectors).all():
        raise ValueError(f"embeddings must contain exactly {EXPECTED_DIM} finite float32 values per text")
    norms = np.linalg.norm(vectors, axis=1)
    if not np.isfinite(norms).all() or np.any(norms <= 1e-10):
        raise ValueError("zero-norm or non-finite embeddings are not searchable")
    return np.ascontiguousarray(vectors / norms[:, None], dtype=np.float32)


async def embed_text(value: str) -> np.ndarray:
    return await embed_text_batch([value])


async def check_embedding_provider() -> bool:
    now = time.monotonic()
    if now - float(embedding_probe_state["checked_at"]) < 60.0:
        return bool(embedding_probe_state["ready"])
    if not EMBEDDING_URL or not EMBEDDING_MODEL or http_client is None:
        embedding_probe_state.update({
            "ready": False,
            "checked_at": now,
            "error": "embedding provider is not configured",
        })
        return False
    try:
        await embed_text_batch(["TSM telemetry embedding-provider readiness probe"])
    except Exception as exc:
        message = str(exc)[:300]
        embedding_probe_state.update({"ready": False, "checked_at": now, "error": message})
        LOG.warning("embedding provider readiness probe failed: %s", message)
        return False
    embedding_probe_state.update({"ready": True, "checked_at": now, "error": None})
    return True


async def process_outbox_once(batch_size: int = 32) -> int:
    if SessionFactory is None or vector_index is None or IdMapIndex is None or not (EMBEDDING_URL and EMBEDDING_MODEL):
        return 0
    processed = 0
    async with SessionFactory() as session:
        async with session.begin():
            await session.execute(text("""
                UPDATE public.tsm_telemetry_vector_outbox
                SET state = 'PENDING', updated_at = now()
                WHERE state = 'PROCESSING' AND updated_at < now() - interval '5 minutes'
            """))
            rows = (await session.execute(text("""
                SELECT vector_id, embedding_text
                FROM public.tsm_telemetry_vector_outbox
                WHERE state = 'PENDING' AND next_attempt_at <= now()
                ORDER BY created_at
                LIMIT :batch_size
                FOR UPDATE SKIP LOCKED
            """), {"batch_size": batch_size})).mappings().all()
            selected = [dict(row) for row in rows]
            for row in selected:
                await session.execute(text("""
                    UPDATE public.tsm_telemetry_vector_outbox
                    SET state = 'PROCESSING', updated_at = now()
                    WHERE vector_id = :vector_id
                """), {"vector_id": row["vector_id"]})
    for row in selected:
        vector_id = validate_vector_id(int(row["vector_id"]))
        try:
            vector = await embed_text(str(row["embedding_text"]))
            async with index_lock:
                if vector_id not in vector_index:
                    vector_index.add_with_ids(vector, np.asarray([vector_id], dtype=np.uint64))
                INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
                vector_index.sync(str(INDEX_PATH))
            async with SessionFactory() as session:
                await session.execute(text("""
                    UPDATE public.tsm_telemetry_vector_outbox
                    SET state = 'INDEXED', attempts = attempts + 1, last_error = NULL,
                        updated_at = now()
                    WHERE vector_id = :vector_id
                """), {"vector_id": vector_id})
                await session.execute(text("""
                    UPDATE public.tsm_telemetry_index_metadata
                    SET indexed_vector_count = (
                        SELECT count(*) FROM public.tsm_telemetry_vector_outbox WHERE state = 'INDEXED'
                    ), updated_at = now()
                    WHERE index_name = 'gage-observations'
                """))
                await session.commit()
            processed += 1
        except Exception as exc:
            LOG.exception("telemetry vector indexing failed for vector_id=%s", vector_id)
            async with SessionFactory() as session:
                await session.execute(text("""
                    UPDATE public.tsm_telemetry_vector_outbox
                    SET state = CASE WHEN attempts >= 9 THEN 'FAILED' ELSE 'PENDING' END,
                        attempts = attempts + 1, last_error = :error,
                        next_attempt_at = now() + interval '30 seconds',
                        updated_at = now()
                    WHERE vector_id = :vector_id
                """), {"vector_id": vector_id, "error": str(exc)[:1000]})
                await session.commit()
    return processed


async def outbox_worker() -> None:
    while not worker_stop.is_set():
        try:
            processed = await process_outbox_once()
            if processed:
                continue
        except Exception:
            LOG.exception("telemetry outbox worker cycle failed")
        try:
            await asyncio.wait_for(worker_stop.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            pass


async def usgs_poll_worker() -> None:
    if POLL_INTERVAL_SECONDS < 60:
        return
    while not worker_stop.is_set():
        if SessionFactory is not None and datum_snapshot is not None and datum_snapshot_sha256 is not None:
            for station in datum_snapshot.get("stations", []):
                if worker_stop.is_set():
                    break
                gate = validate_station_gate(station, datum_snapshot_sha256, datum_snapshot.get("geoid_model", ""))
                if not gate["verified"]:
                    continue
                gauge_id = str(station.get("site_no", ""))
                if not re.fullmatch(r"[0-9]{8}", gauge_id):
                    continue
                try:
                    async with SessionFactory() as session:
                        await ingest_usgs(gauge_id, session)
                except Exception:
                    LOG.exception("scheduled USGS poll failed for station=%s", gauge_id)
        try:
            await asyncio.wait_for(worker_stop.wait(), timeout=POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    global engine, SessionFactory, vector_index, http_client
    global datum_snapshot, datum_snapshot_sha256, worker_task, poll_task
    http_client = httpx.AsyncClient(timeout=httpx.Timeout(20.0), follow_redirects=False)
    try:
        datum_snapshot, datum_snapshot_sha256 = load_datum_snapshot()
    except Exception:
        LOG.exception("datum gate snapshot unavailable; all gauge ingestion is blocked")
        datum_snapshot, datum_snapshot_sha256 = None, None
    if INGEST_TOKEN and len(INGEST_TOKEN) < 32:
        raise RuntimeError("TSM_TELEMETRY_INGEST_TOKEN must contain at least 32 characters")
    if ADMIN_TOKEN and len(ADMIN_TOKEN) < 32:
        raise RuntimeError("TSM_TELEMETRY_ADMIN_TOKEN must contain at least 32 characters")
    if INGEST_TOKEN and ADMIN_TOKEN and hmac.compare_digest(INGEST_TOKEN, ADMIN_TOKEN):
        raise RuntimeError("telemetry ingest and admin tokens must be distinct")
    if DATABASE_URL:
        parsed_database_url = urlsplit(DATABASE_URL)
        if parsed_database_url.scheme == "postgresql":
            database_url = DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif parsed_database_url.scheme == "postgres":
            database_url = DATABASE_URL.replace("postgres://", "postgresql+asyncpg://", 1)
        elif parsed_database_url.scheme == "postgresql+asyncpg":
            database_url = DATABASE_URL
        else:
            raise RuntimeError("TSM_DATABASE_URL must use PostgreSQL with the asyncpg driver")
        if EMBEDDING_URL:
            parsed_embedding_url = urlsplit(EMBEDDING_URL)
            local_embedding = parsed_embedding_url.scheme == "http" and parsed_embedding_url.hostname in {"localhost", "127.0.0.1", "::1"}
            if (parsed_embedding_url.scheme != "https" and not local_embedding) or parsed_embedding_url.username or parsed_embedding_url.password or parsed_embedding_url.query or parsed_embedding_url.fragment:
                raise RuntimeError("TSM_EMBEDDING_URL must use HTTPS (or localhost) without URL credentials or query parameters")
        engine = create_async_engine(database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)
        SessionFactory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.connect() as connection:
                await asyncio.wait_for(connection.execute(text("SELECT 1")), timeout=5.0)
                metadata = (await connection.execute(text("""
                    SELECT dimension, bit_width, indexed_vector_count,
                           calibration_state, embedding_config_sha256
                    FROM public.tsm_telemetry_index_metadata
                    WHERE index_name = 'gage-observations'
                """))).first()
            if metadata is None or int(metadata[0]) != EXPECTED_DIM or int(metadata[1]) != BIT_WIDTH:
                raise RuntimeError("database TurboVec index metadata does not match service configuration")
            if IdMapIndex is None:
                raise RuntimeError("turbovec IdMapIndex is not installed")
            assert_safe_index_path()
            INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
            try:
                vector_index = (
                    IdMapIndex.load(str(INDEX_PATH))
                    if INDEX_PATH.is_file()
                    else IdMapIndex(dim=EXPECTED_DIM, bit_width=BIT_WIDTH)
                )
            except Exception:
                LOG.exception("persisted TurboVec index is corrupt; scheduling deterministic outbox rebuild")
                vector_index = IdMapIndex(dim=EXPECTED_DIM, bit_width=BIT_WIDTH)
            if vector_index.dim != EXPECTED_DIM or vector_index.bit_width != BIT_WIDTH:
                raise RuntimeError("persisted TurboVec index dimensions or bit width do not match configuration")
            vector_index.prepare()
            index_calibration_state = str(vector_index.calibration_state)
            if index_calibration_state not in {"uncalibrated", "calibrated"}:
                raise RuntimeError("persisted TurboVec calibration state is invalid")
            async with engine.connect() as connection:
                indexed_rows = int((await connection.execute(text("""
                    SELECT count(*) FROM public.tsm_telemetry_vector_outbox WHERE state = 'INDEXED'
                """))).scalar_one())
            stored_embedding_hash = str(metadata[4]) if metadata[4] else None
            embedding_config_mismatch = bool(
                EMBEDDING_CONFIG_SHA256 and (
                    (stored_embedding_hash and stored_embedding_hash != EMBEDDING_CONFIG_SHA256)
                    or (indexed_rows > 0 and not stored_embedding_hash)
                )
            )
            needs_rebuild = (
                len(vector_index) != indexed_rows
                or len(vector_index) != int(metadata[2])
                or embedding_config_mismatch
            )
            if needs_rebuild:
                LOG.warning(
                    "rebuilding TurboVec index for count/config drift",
                    extra={"indexed_rows": indexed_rows, "index_rows": len(vector_index),
                           "embedding_config_mismatch": embedding_config_mismatch},
                )
                async with index_lock:
                    vector_index = IdMapIndex(dim=EXPECTED_DIM, bit_width=BIT_WIDTH)
                    vector_index.prepare()
                    if INDEX_PATH.is_file() and not INDEX_PATH.is_symlink():
                        INDEX_PATH.unlink()
                async with engine.begin() as connection:
                    await connection.execute(text("""
                        UPDATE public.tsm_telemetry_vector_outbox
                        SET state = 'PENDING', attempts = 0, last_error = NULL,
                            next_attempt_at = now(), updated_at = now()
                    """))
                    await connection.execute(text("""
                        UPDATE public.tsm_telemetry_index_metadata
                        SET indexed_vector_count = 0,
                            embedding_model = :embedding_model,
                            embedding_config_sha256 = :embedding_hash,
                            calibration_state = 'uncalibrated',
                            calibration_sample_size = NULL,
                            calibration_sample_sha256 = NULL,
                            calibrated_at = NULL,
                            updated_at = now()
                        WHERE index_name = 'gage-observations'
                    """), {
                        "embedding_model": EMBEDDING_MODEL or None,
                        "embedding_hash": EMBEDDING_CONFIG_SHA256,
                    })
            else:
                stored_calibration_state = str(metadata[3])
                async with engine.begin() as connection:
                    if stored_calibration_state == "calibrating":
                        if index_calibration_state == "calibrated":
                            await connection.execute(text("""
                                UPDATE public.tsm_telemetry_index_metadata
                                SET calibration_state = 'calibrated',
                                    calibrated_at = COALESCE(calibrated_at, now()),
                                    updated_at = now()
                                WHERE index_name = 'gage-observations'
                            """))
                        else:
                            await connection.execute(text("""
                                UPDATE public.tsm_telemetry_index_metadata
                                SET calibration_state = 'uncalibrated',
                                    calibration_sample_size = NULL,
                                    calibration_sample_sha256 = NULL,
                                    calibrated_at = NULL,
                                    updated_at = now()
                                WHERE index_name = 'gage-observations'
                            """))
                    elif stored_calibration_state != index_calibration_state:
                        await connection.execute(text("""
                            UPDATE public.tsm_telemetry_index_metadata
                            SET calibration_state = :calibration_state,
                                calibration_sample_size = CASE WHEN :calibration_state = 'uncalibrated' THEN NULL ELSE calibration_sample_size END,
                                calibration_sample_sha256 = CASE WHEN :calibration_state = 'uncalibrated' THEN NULL ELSE calibration_sample_sha256 END,
                                calibrated_at = CASE WHEN :calibration_state = 'uncalibrated' THEN NULL ELSE COALESCE(calibrated_at, now()) END,
                                updated_at = now()
                            WHERE index_name = 'gage-observations'
                        """), {"calibration_state": index_calibration_state})
                    await connection.execute(text("""
                        UPDATE public.tsm_telemetry_index_metadata
                        SET embedding_model = :embedding_model,
                            embedding_config_sha256 = :embedding_hash,
                            updated_at = now()
                        WHERE index_name = 'gage-observations'
                    """), {
                        "embedding_model": EMBEDDING_MODEL or None,
                        "embedding_hash": EMBEDDING_CONFIG_SHA256,
                    })
            worker_stop.clear()
            worker_task = asyncio.create_task(outbox_worker(), name="tsm-telemetry-outbox")
            if datum_snapshot is not None and POLL_INTERVAL_SECONDS >= 60:
                poll_task = asyncio.create_task(usgs_poll_worker(), name="tsm-usgs-poller")
        except Exception:
            LOG.exception("telemetry service startup dependency check failed")
    yield
    worker_stop.set()
    if worker_task is not None:
        await worker_task
        worker_task = None
    if poll_task is not None:
        await poll_task
        poll_task = None
    if vector_index is not None and INDEX_PATH.parent.exists():
        async with index_lock:
            vector_index.write(str(INDEX_PATH))
    if engine is not None:
        await engine.dispose()
    if http_client is not None:
        await http_client.aclose()
    engine = None
    SessionFactory = None
    vector_index = None
    http_client = None


app = FastAPI(
    title="Tri-State Systems Manager Telemetry Gateway",
    version="1.0.0",
    description=(
        "USGS/NWPS telemetry ingestion and SQL-authorized semantic retrieval. "
        "Stage remains in station gage datum unless a separate gage-zero conversion is verified."
    ),
    lifespan=lifespan,
)


@app.middleware("http")
async def request_observability(request: Request, call_next: Any) -> Response:
    supplied_id = request.headers.get("x-request-id", "")
    request_id = supplied_id if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", supplied_id) else uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - started
    route = getattr(request.scope.get("route"), "path", request.url.path)
    key = (request.method, route)
    REQUEST_METRICS[(request.method, route, response.status_code)] += 1
    REQUEST_DURATION_SECONDS[key] += duration
    response.headers["X-Request-ID"] = request_id
    LOG.info(
        "http_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "route": route,
            "status_code": response.status_code,
            "duration_ms": round(duration * 1000, 3),
        },
    )
    return response


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> str:
    lines = [
        "# HELP tsm_http_requests_total HTTP requests handled by the telemetry service.",
        "# TYPE tsm_http_requests_total counter",
    ]
    for (method, route, code), count in sorted(REQUEST_METRICS.items()):
        safe_route = route.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'tsm_http_requests_total{{method="{method}",route="{safe_route}",status="{code}"}} {count}')
    lines.extend([
        "# HELP tsm_http_request_duration_seconds_sum Total request duration by route.",
        "# TYPE tsm_http_request_duration_seconds_sum counter",
    ])
    for (method, route), duration in sorted(REQUEST_DURATION_SECONDS.items()):
        safe_route = route.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'tsm_http_request_duration_seconds_sum{{method="{method}",route="{safe_route}"}} {duration:.9f}')
    return "\n".join(lines) + "\n"


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"service": "tsm-telemetry-service", "status": "ok"}


@app.get("/ready")
async def ready() -> JSONResponse:
    database_ready = False
    if engine is not None:
        try:
            async def ping_database() -> None:
                async with engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
            await asyncio.wait_for(ping_database(), timeout=5.0)
            database_ready = True
        except Exception:
            database_ready = False
    embedding_provider_ready = (
        await check_embedding_provider()
        if database_ready and vector_index is not None else False
    )
    ready_state = (
        database_ready and vector_index is not None and datum_snapshot is not None
        and datum_snapshot_sha256 is not None and embedding_provider_ready
        and bool(INGEST_TOKEN and ADMIN_TOKEN)
    )
    return JSONResponse(
        status_code=200 if ready_state else 503,
        content={
            "ready": ready_state,
            "status": "ready" if ready_state else "not_ready",
            "database": database_ready,
            "vector_index": vector_index is not None,
            "datum_gate": datum_snapshot is not None and datum_snapshot_sha256 is not None,
            "embedding_provider_configured": bool(EMBEDDING_URL and EMBEDDING_MODEL),
            "embedding_provider_ready": embedding_provider_ready,
            "embedding_provider_error": embedding_probe_state["error"],
            "embedding_config_sha256": EMBEDDING_CONFIG_SHA256,
            "calibration_state": str(vector_index.calibration_state) if vector_index is not None else "unavailable",
            "ingest_authorization": bool(INGEST_TOKEN),
            "admin_authorization": bool(ADMIN_TOKEN),
        },
    )


@app.post(
    "/api/v1/ingest/usgs/{gauge_id}",
    response_model=IngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_usgs(
    gauge_id: str = ApiPath(pattern=r"^[0-9]{8}$"),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_ingest_authorization),
) -> IngestResponse:
    if datum_snapshot is None or datum_snapshot_sha256 is None:
        raise HTTPException(status_code=503, detail="verified station datum snapshot unavailable")
    station = station_record(datum_snapshot, gauge_id)
    gate = validate_station_gate(station, datum_snapshot_sha256, datum_snapshot.get("geoid_model", ""))
    if not gate["verified"]:
        raise HTTPException(status_code=422, detail="gauge is not verified for NAVD88/GEOID18 station reference")
    try:
        payload = await fetch_usgs_observations(gauge_id)
        rows = parse_usgs_payload(payload, gauge_id)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"USGS telemetry retrieval failed: {exc}") from exc
    try:
        noaa_metadata = await fetch_noaa_gauge_metadata(gauge_id)
    except (httpx.HTTPError, ValueError) as exc:
        LOG.warning("NWPS metadata unavailable for station=%s: %s", gauge_id, str(exc)[:300])
        noaa_metadata = None
    rejected = max(0, len(payload.get("features", [])) - len(rows))
    if not rows:
        return IngestResponse(status="NO_VALID_OBSERVATIONS", gauge_id=gauge_id, inserted=0, rejected=rejected)
    coords = station.get("coordinates_wgs84")
    if not isinstance(coords, list) or len(coords) != 2:
        raise HTTPException(status_code=422, detail="station snapshot lacks validated WGS84 coordinates")
    lon, lat = float(coords[0]), float(coords[1])
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise HTTPException(status_code=422, detail="station coordinates are outside WGS84 bounds")
    flood = extract_nwps_flood_categories(noaa_metadata)
    inserted = 0
    for row in rows:
        row.update({
            "vertical_datum": "GAGE_DATUM" if row["parameter_code"] == "00065" else None,
            "datum_gate_status": gate["status"],
            "datum_snapshot_sha256": datum_snapshot_sha256,
            "source_content_sha256": hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "source_uri": USGS_LATEST_URL,
            "station_lon": lon,
            "station_lat": lat,
            "nwps_observed_category": flood["observed"],
            "nwps_forecast_category": flood["forecast"],
            "nwps_flood_categories": flood["categories"],
            "nwps_stage_units": flood["stage_units"],
            "nwps_flow_units": flood["flow_units"],
            "nwps_content_sha256": hashlib.sha256(
                json.dumps(noaa_metadata, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest() if noaa_metadata is not None else None,
            "nwps_source_uri": (
                f"{NOAA_GAUGE_URL}/{station.get('nwps_lid')}"
                if noaa_metadata is not None and station.get("nwps_lid") else None
            ),
        })
        embedding_text = build_observation_text(row)
        result = await db.execute(text("""
            INSERT INTO public.tsm_gage_observation
                (time, site_no, parameter_code, value_ft, value_raw, qualifiers, source,
                 vertical_datum, ingested_at, quality_status, quality_code, datum_gate_status,
                 datum_snapshot_sha256, source_content_sha256, source_uri, station_geom,
                 retrieval_id, nwps_observed_category, nwps_forecast_category,
                 nwps_flood_categories, nwps_stage_units, nwps_flow_units,
                 nwps_content_sha256, nwps_source_uri, nwps_retrieved_at)
            VALUES
                (:observed_at, :site_no, :parameter_code,
                 CASE WHEN :parameter_code = '00065' THEN :value ELSE NULL END,
                 :value, :qualifiers, 'usgs', :vertical_datum, now(), :quality_status, :quality_code,
                 :datum_gate_status, :datum_snapshot_sha256, :source_content_sha256,
                 :source_uri, ST_SetSRID(ST_MakePoint(:station_lon, :station_lat), 4326),
                 gen_random_uuid(), :nwps_observed_category, :nwps_forecast_category,
                 CAST(:nwps_flood_categories AS JSONB), :nwps_stage_units, :nwps_flow_units,
                 :nwps_content_sha256, :nwps_source_uri,
                 CASE WHEN :nwps_content_sha256 IS NULL THEN NULL ELSE now() END)
            ON CONFLICT (site_no, parameter_code, time) DO NOTHING
            RETURNING vector_id
        """), {**row, "qualifiers": ",".join(row["qualifiers"])})
        vector_id = result.scalar_one_or_none()
        if vector_id is None:
            continue
        vector_id = validate_vector_id(int(vector_id))
        await db.execute(text("""
            INSERT INTO public.tsm_telemetry_vector_outbox
                (vector_id, observed_at, embedding_text, payload)
            VALUES (:vector_id, :observed_at, :embedding_text, CAST(:payload AS JSONB))
            ON CONFLICT (vector_id) DO NOTHING
        """), {
            "vector_id": vector_id,
            "observed_at": row["observed_at"],
            "embedding_text": embedding_text,
            "payload": json.dumps({
                "site_no": gauge_id, "parameter_code": row["parameter_code"],
                "value": row["value"], "unit": row["unit"],
                "observed_at": row["observed_at"].isoformat(),
                "quality_status": row["quality_status"],
                "quality_code": row["quality_code"],
                "datum_gate_status": gate["status"],
                "vertical_datum": row["vertical_datum"],
                "datum_snapshot_sha256": datum_snapshot_sha256,
                "source_content_sha256": row["source_content_sha256"],
            }, sort_keys=True),
        })
        inserted += 1
    await db.commit()
    return IngestResponse(
        status="ACCEPTED_INDEX_PENDING" if inserted else "DUPLICATE_OBSERVATIONS",
        gauge_id=gauge_id,
        inserted=inserted,
        rejected=rejected,
        reason=(
            "stage remains GAGE_DATUM; no NAVD88 WSE is inferred"
            if noaa_metadata is not None
            else "stage remains GAGE_DATUM; no NAVD88 WSE is inferred; NWPS metadata unavailable"
        ),
    )


@app.post("/api/v1/telemetry/search")
async def hybrid_search(
    request: SearchRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if vector_index is None:
        raise HTTPException(status_code=503, detail="TurboVec index is unavailable")
    query = np.asarray(request.query_embedding, dtype=np.float32)
    if query.shape != (EXPECTED_DIM,) or not np.isfinite(query).all():
        raise HTTPException(status_code=422, detail="query embedding has invalid shape or values")
    norm = float(np.linalg.norm(query))
    if norm <= 1e-10:
        raise HTTPException(status_code=422, detail="query embedding must have non-zero norm")
    query = np.ascontiguousarray((query / norm).reshape(1, EXPECTED_DIM), dtype=np.float32)
    if request.since and request.until and request.since > request.until:
        raise HTTPException(status_code=422, detail="since must not be later than until")
    bbox = request.bbox
    if bbox is not None:
        west, south, east, north = bbox
        if not all(math.isfinite(v) for v in bbox) or not (-180 <= west < east <= 180) or not (-90 <= south < north <= 90):
            raise HTTPException(status_code=422, detail="bbox must be [west,south,east,north] in EPSG:4326")
    where = [
        "datum_gate_status = 'VERIFIED_NAVD88_STATION_REFERENCE'",
        "quality_status IN ('APPROVED','PROVISIONAL')",
        "quality_code IN (1,2)",
        "EXISTS (SELECT 1 FROM public.tsm_telemetry_vector_outbox AS indexed "
        "WHERE indexed.vector_id = telemetry.vector_id AND indexed.state = 'INDEXED')",
    ]
    params: dict[str, Any] = {"limit": request.max_candidates}
    if request.gauge_id:
        where.append("site_no = :gauge_id")
        params["gauge_id"] = request.gauge_id
    if request.since:
        where.append("time >= :since")
        params["since"] = request.since
    if request.until:
        where.append("time <= :until")
        params["until"] = request.until
    if bbox is not None:
        where.append("station_geom && ST_MakeEnvelope(:west,:south,:east,:north,4326)")
        params.update(dict(zip(("west", "south", "east", "north"), bbox)))
    if request.spatial_layer:
        layer = request.spatial_layer
        column_result = await db.execute(text("""
            SELECT f_geometry_column, srid
            FROM public.geometry_columns
            WHERE f_table_schema = 'public' AND f_table_name = :table_name
            ORDER BY f_geometry_column
            LIMIT 1
        """), {"table_name": layer})
        geometry_metadata = column_result.first()
        geometry_column = geometry_metadata[0] if geometry_metadata else None
        layer_srid = int(geometry_metadata[1]) if geometry_metadata else 0
        if (not geometry_column or not SAFE_SQL_IDENTIFIER.fullmatch(str(geometry_column))
                or layer_srid <= 0):
            raise HTTPException(status_code=422, detail=f"spatial layer {layer} is unavailable or has no known SRID")
        where.append(
            f"EXISTS (SELECT 1 FROM public.{layer} AS spatial "
            f"WHERE ST_Intersects(spatial.{geometry_column}, "
            f"ST_Transform(telemetry.station_geom, {layer_srid})))"
        )
    candidates = (await db.execute(text(f"""
        SELECT vector_id
        FROM public.tsm_gage_observation AS telemetry
        WHERE {' AND '.join(where)}
        ORDER BY time DESC
        LIMIT :limit
    """), params)).scalars().all()
    allowed_ids = np.asarray(
        [validate_vector_id(int(value)) for value in candidates], dtype=np.uint64
    )
    if allowed_ids.size == 0:
        return {
            "results": [],
            "candidate_count": 0,
            "returned_count": 0,
            "index": "turbovec-idmap",
            "calibration_state": str(vector_index.calibration_state),
            "filtering": "postgresql-postgis-allowlist-before-vector-search",
        }
    async with index_lock:
        try:
            scores, ids = vector_index.search(query, k=request.k, allowlist=allowed_ids)
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=409, detail=f"semantic index reconciliation required: {exc}") from exc
    matched_ids = [validate_vector_id(int(value)) for value in np.asarray(ids).reshape(-1)]
    score_values = [float(value) for value in np.asarray(scores).reshape(-1)]
    hydrated = (
        await db.execute(
            text("""
                SELECT vector_id, site_no, parameter_code, time, value_ft, value_raw,
                       vertical_datum, quality_status, quality_code, datum_gate_status,
                       datum_snapshot_sha256, source_content_sha256, source_uri,
                       nwps_observed_category, nwps_forecast_category, nwps_flood_categories,
                       nwps_stage_units, nwps_flow_units, nwps_content_sha256, nwps_source_uri,
                       nwps_retrieved_at
                FROM public.tsm_gage_observation
                WHERE vector_id = ANY(:ids)
            """),
            {"ids": [int(i) for i in matched_ids]},
        )
    ).mappings().all()
    by_id = {int(row["vector_id"]): dict(row) for row in hydrated}
    results: list[dict[str, Any]] = []
    for score, vector_id in zip(score_values, matched_ids):
        record = by_id.get(int(vector_id))
        if record is None:
            continue
        record["vector_id"] = str(record["vector_id"])
        results.append({"score": float(score), **record})
    return {
        "results": results,
        "candidate_count": len(allowed_ids),
        "returned_count": len(results),
        "index": "turbovec-idmap",
        "calibration_state": str(vector_index.calibration_state),
        "filtering": "postgresql-postgis-allowlist-before-vector-search",
    }


@app.post("/api/v1/telemetry/search/text")
async def hybrid_text_search(
    request: TextSearchRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        embedding = await embed_text(request.query)
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=f"text embedding unavailable: {exc}") from exc
    search_request = SearchRequest(
        query_embedding=embedding.reshape(-1).tolist(),
        gauge_id=request.gauge_id,
        since=request.since,
        until=request.until,
        bbox=request.bbox,
        spatial_layer=request.spatial_layer,
        k=request.k,
        max_candidates=request.max_candidates,
    )
    return await hybrid_search(search_request, db)


@app.post("/api/v1/telemetry/reconcile")
async def reconcile_index(
    rebuild: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin_authorization),
) -> dict[str, Any]:
    global vector_index
    if rebuild:
        assert_safe_index_path()
        async with index_lock:
            vector_index = IdMapIndex(dim=EXPECTED_DIM, bit_width=BIT_WIDTH)
            vector_index.prepare()
            if INDEX_PATH.exists() and not INDEX_PATH.is_symlink():
                INDEX_PATH.unlink()
        async with engine.begin() as connection:
            await connection.execute(text("""
                UPDATE public.tsm_telemetry_vector_outbox
                SET state = 'PENDING', attempts = 0, last_error = NULL,
                    next_attempt_at = now(), updated_at = now()
            """))
            await connection.execute(text("""
                UPDATE public.tsm_telemetry_index_metadata
                SET indexed_vector_count = 0,
                    calibration_state = 'uncalibrated',
                    calibration_sample_size = NULL,
                    calibration_sample_sha256 = NULL,
                    calibrated_at = NULL,
                    updated_at = now()
                WHERE index_name = 'gage-observations'
            """))
    pending_count = int((await db.execute(text("""
        SELECT count(*) FROM public.tsm_telemetry_vector_outbox
        WHERE state IN ('PENDING','PROCESSING')
    """))).scalar_one())
    return {
        "status": "REBUILD_QUEUED" if rebuild else "RECONCILIATION_QUEUED",
        "pending_count": pending_count,
        "indexed_vector_count": len(vector_index) if vector_index is not None else 0,
        "worker": "continuous-outbox-worker",
    }


@app.post("/api/v1/telemetry/calibrate")
async def calibrate_index(
    request: CalibrationRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_admin_authorization),
) -> dict[str, Any]:
    global vector_index
    if vector_index is None or IdMapIndex is None:
        raise HTTPException(status_code=503, detail="TurboVec index is unavailable")
    if EMBEDDING_CONFIG_SHA256 is None:
        raise HTTPException(status_code=503, detail="embedding model and endpoint must be configured before calibration")

    rows = (await db.execute(text("""
        SELECT vector_id, embedding_text
        FROM public.tsm_telemetry_vector_outbox
        WHERE state IN ('PENDING','PROCESSING','INDEXED')
        ORDER BY random()
        LIMIT :sample_size
    """), {"sample_size": request.sample_size})).mappings().all()
    if len(rows) < request.sample_size:
        raise HTTPException(
            status_code=409,
            detail=f"calibration requires {request.sample_size} eligible outbox observations; only {len(rows)} are available",
        )

    sample_chunks: list[np.ndarray] = []
    try:
        for offset in range(0, request.sample_size, 64):
            batch = rows[offset:offset + 64]
            sample_chunks.append(await embed_text_batch([str(row["embedding_text"]) for row in batch]))
        sample_vectors = np.ascontiguousarray(np.vstack(sample_chunks), dtype=np.float32)
        if sample_vectors.shape != (request.sample_size, EXPECTED_DIM) or not np.isfinite(sample_vectors).all():
            raise ValueError("calibration sample does not match the canonical embedding contract")
        sample_digest = hashlib.sha256()
        for row in rows:
            sample_digest.update(int(row["vector_id"]).to_bytes(8, byteorder="big", signed=False))
        sample_digest.update(sample_vectors.tobytes(order="C"))
        sample_sha256 = sample_digest.hexdigest()
    except (httpx.HTTPError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=502, detail=f"could not prepare a representative calibration sample: {exc}") from exc

    await db.execute(text("""
        UPDATE public.tsm_telemetry_index_metadata
        SET calibration_state = 'calibrating',
            calibration_sample_size = :sample_size,
            calibration_sample_sha256 = :sample_sha256,
            calibrated_at = NULL,
            embedding_model = :embedding_model,
            embedding_config_sha256 = :embedding_hash,
            updated_at = now()
        WHERE index_name = 'gage-observations'
    """), {
        "sample_size": request.sample_size,
        "sample_sha256": sample_sha256,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_hash": EMBEDDING_CONFIG_SHA256,
    })
    await db.commit()

    index_committed = False
    try:
        assert_safe_index_path()
        async with index_lock:
            candidate_index = await asyncio.to_thread(copy.deepcopy, vector_index)
            await asyncio.to_thread(candidate_index.calibrate, sample_vectors)
            await asyncio.to_thread(candidate_index.write, str(INDEX_PATH))
            vector_index = candidate_index
            index_committed = True
        await db.execute(text("""
            UPDATE public.tsm_telemetry_index_metadata
            SET calibration_state = 'calibrated',
                calibrated_at = now(),
                updated_at = now()
            WHERE index_name = 'gage-observations'
        """))
        await db.commit()
    except Exception as exc:
        await db.rollback()
        if not index_committed:
            try:
                await db.execute(text("""
                    UPDATE public.tsm_telemetry_index_metadata
                    SET calibration_state = 'uncalibrated',
                        calibration_sample_size = NULL,
                        calibration_sample_sha256 = NULL,
                        calibrated_at = NULL,
                        updated_at = now()
                    WHERE index_name = 'gage-observations'
                """))
                await db.commit()
            except Exception:
                await db.rollback()
                LOG.exception("could not reset calibration metadata after failed calibration")
            LOG.exception("TurboVec calibration failed; the active index was not replaced")
            raise HTTPException(status_code=500, detail="TurboVec calibration failed; the previous index remains active") from exc
        LOG.exception("calibrated index was persisted but metadata commit failed; startup reconciliation will finish the record")
        raise HTTPException(status_code=503, detail="calibrated index is durable; restart the telemetry service to reconcile metadata") from exc

    return {
        "status": "CALIBRATED",
        "calibration_state": str(vector_index.calibration_state),
        "sample_size": request.sample_size,
        "sample_sha256": sample_sha256,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_config_sha256": EMBEDDING_CONFIG_SHA256,
        "indexed_vector_count": len(vector_index),
    }


@app.get("/api/v1/telemetry/sources")
async def telemetry_sources() -> dict[str, Any]:
    return {
        "usgs": {"url": USGS_LATEST_URL, "parameters": ["00060", "00065"]},
        "noaa_nwps": {"url": NOAA_GAUGE_URL, "flood_categories": ["action", "minor", "moderate", "major"]},
        "datum_gate": {
            "vertical_datum": EXPECTED_VERTICAL_DATUM,
            "geoid_model": EXPECTED_GEOID,
            "station_count": 13,
            "snapshot_sha256": datum_snapshot_sha256,
            "available": datum_snapshot is not None,
        },
        "poll_interval_seconds": POLL_INTERVAL_SECONDS,
        "semantic_index": {
            "engine": "turbovec-IdMapIndex",
            "dimension": EXPECTED_DIM,
            "bit_width": BIT_WIDTH,
            "calibration_state": str(vector_index.calibration_state) if vector_index is not None else "unavailable",
            "embedding_model": EMBEDDING_MODEL or None,
            "embedding_config_sha256": EMBEDDING_CONFIG_SHA256,
            "calibration_policy": "explicit representative-sample calibration; uncalibrated TurboQuant remains fully functional",
        },
        "interpretation": "gage height remains station-relative; station reference verification is not a gage-zero conversion",
    }
