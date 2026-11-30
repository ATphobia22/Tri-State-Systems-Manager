# H3 Environmental Cell Journal API

The companion FastAPI service has a bounded server-side journal in the
migration-managed PostgreSQL database. It complements browser-local
IndexedDB history; it does not silently synchronize local notes or poll
agencies.

## Routes

| Method | Path | Access | Behavior |
|---|---|---|---|
| POST | `/api/environmental/journal` | Bearer-token operator only | Append one H3 cell record; duplicate IDs return 409 and never overwrite |
| GET | `/api/environmental/journal` | Anonymous, read-only | Return explicitly public records only; optional `cellId` filter and stable keyset cursor |

The public read is capped at 200 records per request. A cursor must include
both `beforeRecordedAt` and `beforeRecordId`. Restricted user reports are
never returned by the anonymous endpoint. Public records require an HTTPS
source URI and an operator-attested source-license string; this is not an
independent license determination. Public records also reject common
free-text/private fields such as note, email, phone, address and reporter, plus
short coordinate aliases (`lat`, `lon`, `lng`, `long`, `easting`, `northing`)
and serialized spatial payload keys (`geometry`, `geom`, `WKT`, `GeoJSON`).
Public `values` field names must be ASCII so visually confusable Unicode
characters cannot bypass the normalized privacy-key denylist. The database
append function enforces the same rule independently.
The database append function repeats scalar-value and common private-key checks,
rejects HTTPS user-info and credential-bearing query keys (including percent-
encoded names), and rejects fragments or non-HTTPS/non-URN source URIs. This
prevents direct use of the writer capability from bypassing the HTTP layer;
encoded query-key names fail closed.

Observed records require both `sourceUri` and a 64-character operator-supplied
`sourceSha256`. The API does **not** fetch source URLs or verify that declared
source hash against source bytes; it stores `sourceHashVerification` as
`operator-declared-not-fetched`. The server separately computes a canonical
`payloadSha256` over the submitted record.
H3 cell IDs are validated with h3-py and stored as stable 15-character
lowercase indexes. Timestamps require an explicit UTC offset and are
normalized to UTC at microsecond precision; higher precision is rejected,
not silently truncated.

## Database semantic H3 validation

The PostgreSQL function `tsm.is_valid_h3_cell_id(text)` independently validates
the H3 index bit layout before the journal CHECK constraint permits a cell ID.
It checks cell mode, reserved bits, resolution, base-cell range, active
resolution digits, unused trailing digits, and the pentagon deleted
subsequence. The SECURITY DEFINER append function and its dedicated writer
capability therefore cannot rely solely on HTTP-layer `h3-py` validation or
the lexical 15-character hexadecimal check.

The real PostgreSQL regression includes a valid pentagon descendant whose
leading active digits are `0,2` and a corresponding invalid deleted-subsequence
index. It verifies both the validator result and direct writer-role rejection.
The database constraint also checks pre-existing rows before installation;
invalid historical rows cause the migration to fail rather than being silently
rewritten.

## Required deployment configuration

- `TSM_ENVIRONMENTAL_JOURNAL_READ_DSN`: a separately managed login role
  that inherits `tsm_environmental_journal_reader`; it can SELECT only from
  the public-only view, not the base journal table.
- `TSM_ENVIRONMENTAL_JOURNAL_WRITE_DSN`: a different login role that
  inherits `tsm_environmental_journal_writer`; it can EXECUTE only the
  append function and has no direct table SELECT or DML privilege.
- `TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_TOKEN`: rotated service-to-service
  bearer secret, minimum 32 characters. Never put it in browser code or a
  public build.
- `TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT`: configured operator/service
  subject recorded with each append.

Apply `database/migrations/20261128_environmental_cell_journal.sql` followed
by `database/migrations/20261129_environmental_journal_role_boundary.sql`
with the canonical migration runner. The second migration creates the
non-login, non-superuser group roles, the security-barrier public view, and
the SECURITY DEFINER append function. It fails rather than silently
downgrading an existing group role that has LOGIN or elevated attributes. It also rejects reader, writer, or append-owner groups that are themselves members of another role, preventing inherited privileges from bypassing the table and append boundaries.

A DBA must create or select two distinct login roles using the deployment's
secret-management process, then grant the matching group membership:

```sql
-- Substitute the actual, separately managed login role identifiers.
GRANT tsm_environmental_journal_reader TO journal_read_login;
GRANT tsm_environmental_journal_writer TO journal_write_login;
```

Do not grant either login role membership in the migration owner, table
owner, or another role that has broader journal access. Do not reuse the same
login for both DSNs. Keep credentials out of the repository and inject each
DSN only into the companion service.

The read view filters `visibility = 'public'` and omits `recorded_by`.
The writer group has EXECUTE on the append function only. The function is
owned by the dedicated NOLOGIN append-owner role, which receives INSERT plus
column-level SELECT on only `record_id` and `ingested_at`; its temporary schema
CREATE grant is revoked after ownership transfer.
The base table remains inaccessible to both application groups. The original
append-only UPDATE/DELETE/TRUNCATE trigger remains active.

## Evidence boundary

- No background weather polling or hidden scheduler is started.
- The local H3 scheduler in the TSM console remains a separate browser-local
  queue; this API is the shared append/read journal.
- Gage stage retains the source station datum. The journal does not convert
  stage to NAVD88, infer WSE, generate flood forecasts, or certify engineering.
- Simulated records remain explicitly `simulated`; user reports remain
  `restricted` unless separately reviewed for publication.
- Anonymous readers cannot enumerate restricted records or operator subjects.
- The operator token is a deployment credential, not proof of an individual
  licensed engineer's authority. Human engineering and regulatory review
  remain separate.
