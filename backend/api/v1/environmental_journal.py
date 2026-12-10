"""Append-only, source-linked H3 environmental journal API.

Anonymous clients can read only explicitly published records. Appends require
a service-operator bearer token and are stored in migration-managed PostgreSQL.
This module does not poll agencies, infer datums, or promote user reports to
authoritative observations.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
import os
import re
from typing import Any, Literal
from urllib.parse import parse_qsl, urlsplit

import h3
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field


router = APIRouter(tags=["Environmental journal"])
journal_bearer = HTTPBearer(auto_error=False)

_RECORD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_ISO_INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$")
# Public values are scalar JSON, but field names are untrusted input. Normalize
# separators/case before checking fragments so aliases such as postalAddress,
# contact_email, reporterName, gpsLatitude, or deviceId cannot bypass the
# privacy boundary. User-reported free text remains restricted by default.
_PRIVATE_PUBLIC_KEY_EXACT = frozenset({"account", "child", "face", "minor", "owner", "resident", "vehicle", "lat", "lon", "lng", "long", "easting", "northing", "geom", "geometry", "wkt", "geojson", "latwgs84", "lonwgs84", "lngwgs84", "longwgs84", "latdeg", "londeg", "lngdeg", "longdeg", "latdecimal", "londecimal", "lngdecimal", "longdecimal"})
_PRIVATE_PUBLIC_KEY_FRAGMENTS = (
    "accountid", "accountnumber", "accounttoken", "address", "bankaccount",
    "bankcard", "bankrouting", "birth", "casefile", "caseid", "casenumber",
    "childcontact", "childid", "childname", "clientip", "comment", "contact",
    "coordinate", "coordinates", "credential", "device", "diagnosis", "dob",
    "email", "facialimage", "facialrecognition", "geolocation", "gps",
    "healthrecord", "household", "image", "incidentaddress", "incidentcontact",
    "incidentreport", "ipaddress", "ipaddr", "ipv4", "ipv6", "latitude",
    "licenseplate", "location", "longitude", "medical", "minorcontact",
    "minorid", "minorname", "name", "note", "owneraddress", "ownercontact",
    "ownerid", "ownername", "parceladdress", "parcelcontact", "parcelid",
    "parcelnumber", "parcelowner", "passport", "password", "patient", "payment",
    "person", "phone", "photo", "postal", "propertyaddress", "propertycontact",
    "propertyid", "propertyowner", "remoteip", "reporter", "residentaddress",
    "residentcontact", "residentname", "secret", "session", "socialsecurity",
    "sourceip", "ssn", "street", "taxid", "token", "user", "vehicleid",
    "vehicleowner", "vehicleplate", "vin", "zipcode",
)


def _is_private_public_value_key(key: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "", key.casefold())
    return normalized in _PRIVATE_PUBLIC_KEY_EXACT or any(
        fragment in normalized for fragment in _PRIVATE_PUBLIC_KEY_FRAGMENTS
    )


class EnvironmentalRecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    record_id: str = Field(alias="recordId", min_length=1, max_length=160)
    cell_id: str = Field(alias="cellId", min_length=15, max_length=15)
    recorded_at: str = Field(alias="recordedAt", min_length=20, max_length=40)
    kind: Literal["weather", "season", "visitation", "environment"]
    evidence_class: Literal["observed", "derived", "simulated"] = Field(alias="evidenceClass")
    source_uri: str | None = Field(default=None, alias="sourceUri", max_length=2048)
    source_sha256: str | None = Field(default=None, alias="sourceSha256", min_length=64, max_length=64)
    source_license: str | None = Field(default=None, alias="sourceLicense", max_length=256)
    visibility: Literal["restricted", "public"] = "restricted"
    values: dict[str, Any] = Field(default_factory=dict)


class DuplicateEnvironmentalRecord(ValueError):
    """A stable record ID already exists; append never overwrites."""


class EnvironmentalJournalStorageError(RuntimeError):
    """Database storage is unavailable or not configured."""


def _parse_instant(raw: str, field: str) -> datetime:
    if not isinstance(raw, str) or not _ISO_INSTANT.fullmatch(raw):
        raise ValueError(f"{field} must be an ISO-8601 instant with an explicit offset and at most microsecond precision.")
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid calendar instant.") from exc
    if parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a UTC offset.")
    return parsed.astimezone(timezone.utc)


def _iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


_SENSITIVE_QUERY_KEY_NAMES = frozenset({
    "accesstoken",
    "apikey",
    "auth",
    "authorization",
    "clientsecret",
    "credential",
    "key",
    "password",
    "passwd",
    "secret",
    "signature",
    "sig",
    "token",
    "xamzcredential",
    "xamzsecuritytoken",
    "xamzsignature",
    "xgoogcredential",
    "xgoogsignature",
})


def _has_sensitive_query_key(query: str) -> bool:
    try:
        pairs = parse_qsl(query, keep_blank_values=True, max_num_fields=64)
    except ValueError as exc:
        raise ValueError("sourceUri query parameters are invalid or excessive.") from exc

    for key, _ in pairs:
        normalized = re.sub(r"[^a-z0-9]", "", key.casefold())
        if normalized in _SENSITIVE_QUERY_KEY_NAMES or normalized.endswith(
            (
                "accesstoken",
                "apitoken",
                "authtoken",
                "bearertoken",
                "idtoken",
                "refreshtoken",
                "sessiontoken",
                "oauthtoken",
                "apikey",
                "clientsecret",
                "secretaccesskey",
                "privatekey",
                "accesskeyid",
                "accesskey",
                "credential",
                "password",
                "passwd",
                "signature",
                "securitytoken",
                "token",
                "secret",
                "sessionid",
                "jwt",
            )
        ):
            return True
    return False


def _validate_source_uri(value: str) -> str:
    value = value.strip()
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("sourceUri is invalid.") from exc

    # The PostgreSQL capability rejects percent-encoded query parameter
    # names to avoid parser differentials. Reject them here as a 422 instead
    # of allowing a valid-looking URL to fail later as a storage 503.
    if any("%" in pair.split("=", 1)[0] for pair in parsed.query.split("&")):
        raise ValueError("sourceUri query parameter names must not be percent-encoded.")

    if _has_sensitive_query_key(parsed.query):
        raise ValueError("sourceUri must not contain embedded credentials or secret query parameters.")

    if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password and not parsed.fragment:
        return value
    if parsed.scheme == "urn" and parsed.path and not parsed.netloc and not parsed.fragment:
        return value
    raise ValueError("sourceUri must be an HTTPS URL or URN; it is stored, never fetched.")


def normalize_environmental_record(record: EnvironmentalRecordInput) -> dict[str, Any]:
    if not _RECORD_ID.fullmatch(record.record_id):
        raise ValueError("recordId contains unsupported characters.")
    cell_id = record.cell_id.lower()
    try:
        valid_cell = h3.is_valid_cell(cell_id)
    except (TypeError, ValueError):
        valid_cell = False
    if not valid_cell:
        raise ValueError("cellId must be a valid H3 cell index.")

    recorded_at = _iso_utc(_parse_instant(record.recorded_at, "recordedAt"))
    source_uri = _validate_source_uri(record.source_uri) if record.source_uri is not None else None
    source_sha256 = record.source_sha256.lower() if record.source_sha256 is not None else None
    if source_sha256 is not None and not _SHA256.fullmatch(source_sha256):
        raise ValueError("sourceSha256 must be a 64-character SHA-256 digest.")
    if record.evidence_class == "observed" and (source_uri is None or source_sha256 is None):
        raise ValueError("Observed records require sourceUri and sourceSha256.")
    source_license = record.source_license.strip() if record.source_license is not None else None
    if source_license == "":
        raise ValueError("sourceLicense cannot be empty.")
    if record.visibility == "public":
        if source_uri is None or not source_uri.startswith("https://") or not source_license:
            raise ValueError("Public records require an HTTPS sourceUri and an operator-attested sourceLicense.")

    values: dict[str, str | int | float | bool | None] = {}
    for key, value in record.values.items():
        if not isinstance(key, str) or not key or len(key) > 128:
            raise ValueError("values keys must be non-empty strings of at most 128 characters.")
        if not (value is None or isinstance(value, (str, int, float, bool))):
            raise ValueError("values must contain only scalar JSON values.")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("values cannot contain NaN or infinite numbers.")
        if isinstance(value, str) and len(value) > 4096:
            raise ValueError("values strings cannot exceed 4096 characters.")
        if record.visibility == "public" and not key.isascii():
            raise ValueError("Public records require ASCII field names.")
        if record.visibility == "public" and _is_private_public_value_key(key):
            raise ValueError(f"Public records cannot expose the private field '{key}'.")
        values[key] = value

    normalized = {
        "recordId": record.record_id,
        "cellId": cell_id,
        "recordedAt": recorded_at,
        "kind": record.kind,
        "evidenceClass": record.evidence_class,
        "sourceUri": source_uri,
        "sourceSha256": source_sha256,
        "sourceHashVerification": "operator-declared-not-fetched" if source_sha256 is not None else "not-applicable",
        "sourceLicense": source_license,
        "visibility": record.visibility,
        "values": values,
    }
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > 32 * 1024:
        raise ValueError("Environmental journal record exceeds the 32 KiB canonical payload limit.")
    normalized["payloadSha256"] = hashlib.sha256(encoded).hexdigest()
    return normalized


class PostgresEnvironmentalJournal:
    """Separate read and write DSNs so anonymous reads never use insert rights."""

    def __init__(self, read_dsn: str, write_dsn: str) -> None:
        self._read_dsn = read_dsn.strip() if isinstance(read_dsn, str) else ""
        self._write_dsn = write_dsn.strip() if isinstance(write_dsn, str) else ""

    @staticmethod
    def _connect(dsn: str):
        if not dsn:
            raise EnvironmentalJournalStorageError("Journal database role is not configured.")
        try:
            import psycopg2
            return psycopg2.connect(dsn)
        except Exception as exc:
            raise EnvironmentalJournalStorageError("PostgreSQL journal storage is unavailable.") from exc

    def append(self, record: dict[str, Any], recorded_by: str) -> dict[str, str]:
        values_json = json.dumps(record["values"], sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        connection = self._connect(self._write_dsn)
        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        """SELECT appended_record_id, appended_ingested_at
                        FROM tsm.append_environmental_cell_journal(
                          %s, %s, %s::timestamptz, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s
                        )""",
                        (
                            record["recordId"], record["cellId"], record["recordedAt"],
                            record["kind"], record["evidenceClass"], record["sourceUri"],
                            record["sourceSha256"], record["sourceHashVerification"], record["sourceLicense"], record["visibility"],
                            values_json, record["payloadSha256"], recorded_by,
                        ),
                    )
                    row = cursor.fetchone()
                    if row is None:
                        raise DuplicateEnvironmentalRecord("recordId already exists; journal entries are never overwritten.")
                    return {
                        "recordId": row[0],
                        "payloadSha256": record["payloadSha256"],
                        "ingestedAt": _iso_utc(row[1]),
                        "visibility": record["visibility"],
                        "sourceHashVerification": record["sourceHashVerification"],
                    }
        except DuplicateEnvironmentalRecord:
            raise
        except Exception as exc:
            raise EnvironmentalJournalStorageError("PostgreSQL journal append failed.") from exc
        finally:
            connection.close()

    def read_public(
        self,
        cell_id: str | None,
        before_recorded_at: str | None,
        before_record_id: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if cell_id is not None:
            clauses.append("cell_id = %s")
            params.append(cell_id)
        if before_recorded_at is not None and before_record_id is not None:
            clauses.append("(recorded_at, record_id) < (%s::timestamptz, %s)")
            params.extend([before_recorded_at, before_record_id])
        params.append(limit)
        query = f"""SELECT record_id, cell_id, recorded_at, kind, evidence_class,
                           source_uri, source_sha256, source_hash_verification, source_license, values_json,
                           payload_sha256, ingested_at
                    FROM tsm.environmental_cell_journal_public
                    {"WHERE " + " AND ".join(clauses) if clauses else ""}
                    ORDER BY recorded_at DESC, record_id DESC
                    LIMIT %s"""
        connection = self._connect(self._read_dsn)
        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(query, tuple(params))
                    rows = cursor.fetchall()
            result = []
            for row in rows:
                values = row[9] if isinstance(row[9], dict) else json.loads(row[9])
                result.append({
                    "recordId": row[0],
                    "cellId": row[1],
                    "recordedAt": _iso_utc(row[2]),
                    "kind": row[3],
                    "evidenceClass": row[4],
                    "sourceUri": row[5],
                    "sourceSha256": row[6].strip() if row[6] else None,
                    "sourceHashVerification": row[7],
                    "sourceLicense": row[8],
                    "values": values,
                    "payloadSha256": row[10].strip(),
                    "ingestedAt": _iso_utc(row[11]),
                })
            return result
        except Exception as exc:
            raise EnvironmentalJournalStorageError("PostgreSQL journal read failed.") from exc
        finally:
            connection.close()


def get_journal_store() -> PostgresEnvironmentalJournal:
    return PostgresEnvironmentalJournal(
        os.environ.get("TSM_ENVIRONMENTAL_JOURNAL_READ_DSN", ""),
        os.environ.get("TSM_ENVIRONMENTAL_JOURNAL_WRITE_DSN", ""),
    )


def require_journal_operator(
    credentials: HTTPAuthorizationCredentials | None = Depends(journal_bearer),
) -> str:
    expected = os.environ.get("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_TOKEN", "")
    subject = os.environ.get("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT", "").strip()
    if len(expected) < 32 or not subject:
        raise HTTPException(status_code=503, detail={"code": "ENVIRONMENTAL_JOURNAL_OPERATOR_AUTH_NOT_CONFIGURED"})
    supplied = credentials.credentials if credentials is not None and credentials.scheme.lower() == "bearer" else ""
    # compare_digest(str, str) raises TypeError for non-ASCII credentials.
    # Compare UTF-8 bytes instead so malformed/untrusted header text is rejected
    # as an authentication failure, never surfaced as an unhandled 500.
    supplied_bytes = supplied.encode("utf-8", errors="surrogatepass")
    expected_bytes = expected.encode("utf-8", errors="surrogatepass")
    if not supplied or not hmac.compare_digest(supplied_bytes, expected_bytes):
        raise HTTPException(status_code=401, detail={"code": "ENVIRONMENTAL_JOURNAL_OPERATOR_AUTH_REQUIRED"})
    if len(subject) > 128:
        raise HTTPException(status_code=503, detail={"code": "ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT_INVALID"})
    return subject


@router.post("/api/environmental/journal", status_code=201)
def append_environmental_record(
    request: EnvironmentalRecordInput,
    recorded_by: str = Depends(require_journal_operator),
    store: PostgresEnvironmentalJournal = Depends(get_journal_store),
) -> dict[str, Any]:
    try:
        record = normalize_environmental_record(request)
        receipt = store.append(record, recorded_by)
    except DuplicateEnvironmentalRecord as exc:
        raise HTTPException(status_code=409, detail={"code": "ENVIRONMENTAL_RECORD_ALREADY_EXISTS"}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "ENVIRONMENTAL_RECORD_INVALID", "message": str(exc)}) from exc
    except EnvironmentalJournalStorageError as exc:
        raise HTTPException(status_code=503, detail={"code": "ENVIRONMENTAL_JOURNAL_STORAGE_UNAVAILABLE"}) from exc
    return {"ok": True, "status": "APPENDED", **receipt, "humanAuthorityRemainsFinal": True}


@router.get("/api/environmental/journal")
def read_environmental_records(
    cell_id: str | None = Query(default=None, alias="cellId", min_length=15, max_length=15),
    before_recorded_at: str | None = Query(default=None, alias="beforeRecordedAt", min_length=20, max_length=40),
    before_record_id: str | None = Query(default=None, alias="beforeRecordId", min_length=1, max_length=160),
    limit: int = Query(default=100, ge=1, le=200),
    store: PostgresEnvironmentalJournal = Depends(get_journal_store),
) -> dict[str, Any]:
    if (before_recorded_at is None) != (before_record_id is None):
        raise HTTPException(status_code=422, detail={"code": "ENVIRONMENTAL_CURSOR_INCOMPLETE"})
    normalized_cell = None
    if cell_id is not None:
        normalized_cell = cell_id.lower()
        try:
            if not h3.is_valid_cell(normalized_cell):
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail={"code": "ENVIRONMENTAL_CELL_ID_INVALID"})
    cursor_time = None
    if before_recorded_at is not None:
        try:
            cursor_time = _iso_utc(_parse_instant(before_recorded_at, "beforeRecordedAt"))
            if not _RECORD_ID.fullmatch(before_record_id or ""):
                raise ValueError("beforeRecordId is invalid.")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "ENVIRONMENTAL_CURSOR_INVALID"}) from exc
    try:
        rows = store.read_public(normalized_cell, cursor_time, before_record_id, limit + 1)
    except EnvironmentalJournalStorageError as exc:
        raise HTTPException(status_code=503, detail={"code": "ENVIRONMENTAL_JOURNAL_STORAGE_UNAVAILABLE"}) from exc
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = None
    if has_more and items:
        next_cursor = {"beforeRecordedAt": items[-1]["recordedAt"], "beforeRecordId": items[-1]["recordId"]}
    return {
        "items": items,
        "count": len(items),
        "hasMore": has_more,
        "nextCursor": next_cursor,
        "visibilityScope": "public-only",
    }
