from __future__ import annotations

import h3
import pytest
from types import SimpleNamespace
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.api.v1.environmental_journal import (
    DuplicateEnvironmentalRecord,
    EnvironmentalRecordInput,
    get_journal_store,
    normalize_environmental_record,
    require_journal_operator,
)
from backend.app.main import app


class FakeJournalStore:
    def __init__(self):
        self.records = {}
        self.read_calls = []

    def append(self, record, recorded_by):
        if record["recordId"] in self.records:
            raise DuplicateEnvironmentalRecord("duplicate")
        self.records[record["recordId"]] = {**record, "recordedBy": recorded_by, "ingestedAt": "2026-11-28T00:00:00Z"}
        return {
            "recordId": record["recordId"],
            "payloadSha256": record["payloadSha256"],
            "ingestedAt": "2026-11-28T00:00:00Z",
            "visibility": record["visibility"],
            "sourceHashVerification": record["sourceHashVerification"],
        }

    def read_public(self, cell_id, before_recorded_at, before_record_id, limit):
        self.read_calls.append((cell_id, before_recorded_at, before_record_id, limit))
        records = [r for r in self.records.values() if r["visibility"] == "public"]
        if cell_id:
            records = [r for r in records if r["cellId"] == cell_id]
        return [{key: value for key, value in record.items() if key != "recordedBy"} for record in records[:limit]]


@pytest.fixture
def journal_client(monkeypatch):
    store = FakeJournalStore()
    app.dependency_overrides[get_journal_store] = lambda: store
    monkeypatch.setenv("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_TOKEN", "x" * 48)
    monkeypatch.setenv("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT", "ci-operator")
    with TestClient(app) as client:
        yield client, store
    app.dependency_overrides.pop(get_journal_store, None)


def record_payload(**overrides):
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    payload = {
        "recordId": "usgs-stage-03378500-20261128T120000Z",
        "cellId": cell,
        "recordedAt": "2026-11-28T12:00:00-06:00",
        "kind": "weather",
        "evidenceClass": "observed",
        "sourceUri": "https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items",
        "sourceSha256": "a" * 64,
        "sourceLicense": "USGS public domain",
        "visibility": "public",
        "values": {"stage_ft": 8.25, "approval_status": "Provisional"},
    }
    payload.update(overrides)
    return payload


def test_public_write_requires_operator_bearer_token(journal_client):
    client, _ = journal_client
    payload = record_payload()
    assert client.post("/api/environmental/journal", json=payload).status_code == 401
    headers = {"Authorization": "Bearer " + "x" * 48}
    assert client.post("/api/environmental/journal", json=payload, headers=headers).status_code == 201
    assert client.post(
        "/api/environmental/journal",
        json=record_payload(recordId="bad-auth"),
        headers={"Authorization": "Bearer wrong"},
    ).status_code == 401


def test_non_ascii_operator_credential_returns_401(monkeypatch):
    monkeypatch.setenv("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_TOKEN", "x" * 48)
    monkeypatch.setenv("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT", "ci-operator")
    credentials = SimpleNamespace(scheme="bearer", credentials=chr(233) * 48)
    with pytest.raises(HTTPException) as exc:
        require_journal_operator(credentials)
    assert exc.value.status_code == 401


def test_public_read_is_anonymous_and_returns_only_public_records(journal_client):
    client, store = journal_client
    payload = record_payload()
    response = client.post(
        "/api/environmental/journal",
        json=payload,
        headers={"Authorization": "Bearer " + "x" * 48},
    )
    assert response.status_code == 201
    receipt = response.json()
    assert receipt["status"] == "APPENDED"
    assert len(receipt["payloadSha256"]) == 64
    assert receipt["sourceHashVerification"] == "operator-declared-not-fetched"
    assert receipt["humanAuthorityRemainsFinal"] is True

    read = client.get("/api/environmental/journal", params={"cellId": payload["cellId"]})
    assert read.status_code == 200
    body = read.json()
    assert body["visibilityScope"] == "public-only"
    assert body["count"] == 1
    assert body["items"][0]["cellId"] == payload["cellId"]
    assert "recordedBy" not in body["items"][0]
    assert store.read_calls[-1][0] == payload["cellId"]


def test_restricted_user_report_is_not_returned_by_public_journal(journal_client):
    client, _ = journal_client
    payload = record_payload(
        recordId="user-visit-0001",
        kind="visitation",
        sourceUri="urn:tsm:user-reported:visitation:user-visit-0001",
        sourceLicense=None,
        visibility="restricted",
        values={"reportingMode": "user-reported", "verificationStatus": "not-independently-verified", "note": "Private field note"},
    )
    response = client.post(
        "/api/environmental/journal",
        json=payload,
        headers={"Authorization": "Bearer " + "x" * 48},
    )
    assert response.status_code == 201
    assert client.get("/api/environmental/journal").json()["count"] == 0


@pytest.mark.parametrize(
    "secret_query_key",
    [
        "api_key", "access_token", "client-secret", "X-Amz-Signature", "key",
        "api_token", "auth_token", "refresh_token", "id_token", "session_token",
        "session_id", "aws_access_key_id", "aws_secret_access_key", "private_key", "jwt",
    ],
)
def test_source_uri_rejects_embedded_query_credentials(secret_query_key):
    payload = record_payload(
        sourceUri=f"https://api.example.gov/observations?{secret_query_key}=credential-value",
    )
    with pytest.raises(ValueError, match="credential"):
        normalize_environmental_record(EnvironmentalRecordInput.model_validate(payload))


def test_source_uri_rejects_percent_encoded_query_parameter_names():
    # The database capability rejects percent-encoded query keys. The HTTP
    # validator must reject them as a client error before attempting storage.
    payload = record_payload(
        sourceUri="https://api.example.gov/observations?f%69lter=latest",
    )
    with pytest.raises(ValueError, match="percent-encoded"):
        normalize_environmental_record(EnvironmentalRecordInput.model_validate(payload))


def test_observed_records_require_source_receipt_and_public_records_require_license():
    cell = h3.latlng_to_cell(38.15, -87.89, 9)
    base = {
        "recordId": "record-1",
        "cellId": cell,
        "recordedAt": "2026-11-28T12:00:00Z",
        "kind": "environment",
        "evidenceClass": "observed",
        "values": {},
    }
    with pytest.raises(ValueError, match="sourceUri and sourceSha256"):
        normalize_environmental_record(EnvironmentalRecordInput.model_validate(base))
    with pytest.raises(ValueError, match="sourceLicense"):
        normalize_environmental_record(EnvironmentalRecordInput.model_validate({
            **base,
            "sourceUri": "https://agency.example/data",
            "sourceSha256": "b" * 64,
            "visibility": "public",
        }))


def test_rejects_invalid_h3_time_nested_values_nonfinite_and_public_notes():
    base = record_payload()
    for invalid in [
        {**base, "cellId": "not-an-h3-cell"},
        {**base, "recordedAt": "2026-11-28T12:00:00"},
        {**base, "recordedAt": "2026-11-28T12:00:00.123456789Z"},
        {**base, "values": {"nested": {"unsafe": True}}},
        {**base, "values": {"temperature": float("nan")}},
        {**base, "values": {"note": "private"}},
    ]:
        with pytest.raises(ValueError):
            normalize_environmental_record(EnvironmentalRecordInput.model_validate(invalid))


@pytest.mark.parametrize(
    "private_key",
    [
        "postalAddress",
        "contactEmail",
        "reporterName",
        "deviceId",
        "user_id",
        "gpsLatitude",
        "lat",
        "lon",
        "lng",
        "long",
        "easting",
        "northing",
        "geom",
        "geometry",
        "wkt",
        "geojson",
        "latwgs84",
        "lonwgs84",
        "lngwgs84",
        "longwgs84",
        "latdeg",
        "londeg",
        "lngdeg",
        "longdeg",
        "latdecimal",
        "londecimal",
        "lngdecimal",
        "longdecimal",
        "locationNote",
        "phoneNumber",
        "session_token",
        "dateOfBirth",
        "ssn",
        "socialSecurityNumber",
        "medicalRecordNumber",
        "location",
        "coordinates",
        "parcelId",
        "licensePlate",
        "clientIp",
        "bankAccount",
        "caseNumber",
        "childName",
        "residentAddress",
        "vehiclePlate",
        "facialImage",
        "incidentReport",
        "accountNumber",
    ],
)
def test_public_records_reject_private_key_aliases(private_key):
    payload = record_payload(values={private_key: "must-not-be-public"})
    with pytest.raises(ValueError, match="private field"):
        normalize_environmental_record(EnvironmentalRecordInput.model_validate(payload))

@pytest.mark.parametrize(
    "public_key",
    ["surfaceTemperatureC", "bankfullStageFt", "minorFloodStage", "vehicleCount", "residentCount", "caseType"],
)
def test_public_environmental_measurement_keys_are_not_blocked(public_key):
    payload = record_payload(values={public_key: 1.0})
    normalized = normalize_environmental_record(EnvironmentalRecordInput.model_validate(payload))
    assert public_key in normalized["values"]


def test_openapi_marks_operator_write_as_bearer_authenticated():
    schema = app.openapi()
    operation = schema["paths"]["/api/environmental/journal"]["post"]
    assert {"HTTPBearer": []} in operation["security"]
    assert "HTTPBearer" in schema["components"]["securitySchemes"]


def test_public_cursor_requires_both_components(journal_client):
    client, _ = journal_client
    response = client.get("/api/environmental/journal", params={"beforeRecordedAt": "2026-11-28T00:00:00Z"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ENVIRONMENTAL_CURSOR_INCOMPLETE"


def test_duplicate_record_id_never_overwrites(journal_client):
    client, store = journal_client
    payload = record_payload()
    headers = {"Authorization": "Bearer " + "x" * 48}
    assert client.post("/api/environmental/journal", json=payload, headers=headers).status_code == 201
    duplicate = client.post("/api/environmental/journal", json=payload, headers=headers)
    assert duplicate.status_code == 409
    assert len(store.records) == 1


def test_database_roles_fail_closed_when_read_dsn_is_missing(monkeypatch):
    app.dependency_overrides.pop(get_journal_store, None)
    monkeypatch.setenv("TSM_ENVIRONMENTAL_JOURNAL_READ_DSN", "")
    with TestClient(app) as client:
        response = client.get("/api/environmental/journal")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ENVIRONMENTAL_JOURNAL_STORAGE_UNAVAILABLE"


def test_migration_declares_append_only_and_revokes_public_access():
    from pathlib import Path
    migration = Path(__file__).resolve().parents[2] / "database" / "migrations" / "20261128_environmental_cell_journal.sql"
    sql = migration.read_text(encoding="utf-8")
    assert "BEFORE UPDATE OR DELETE" in sql
    assert "source_hash_verification text NOT NULL" in sql
    assert "BEFORE TRUNCATE" in sql
    assert "REVOKE ALL ON TABLE tsm.environmental_cell_journal FROM PUBLIC" in sql
    assert "payload_sha256" in sql
    assert "source_hash_verification" in sql
    assert "cell_id" in sql


def test_operator_configuration_fails_closed(monkeypatch):
    app.dependency_overrides.pop(get_journal_store, None)
    monkeypatch.delenv("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_TOKEN", raising=False)
    monkeypatch.delenv("TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/environmental/journal", json=record_payload())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ENVIRONMENTAL_JOURNAL_OPERATOR_AUTH_NOT_CONFIGURED"



def test_source_uri_allows_non_secret_oauth_metadata_query_keys():
    source_uri = "https://api.example.gov/observations?token_type=Bearer&expires_in=3600"
    normalized = normalize_environmental_record(
        EnvironmentalRecordInput.model_validate(record_payload(sourceUri=source_uri))
    )
    assert normalized["sourceUri"] == source_uri


def test_public_records_reject_non_ascii_private_key_confusables():
    # Cyrillic small a (U+0430) is visually similar to ASCII "a". The
    # privacy-key normalizer must not let a confusable bypass "password".
    confusable_password = "p\u0430ssword"
    payload = record_payload(values={confusable_password: "must-not-be-public"})
    with pytest.raises(ValueError, match="ASCII"):
        normalize_environmental_record(EnvironmentalRecordInput.model_validate(payload))
