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
free-text/private fields such as note, email, phone, address and reporter.

Observed records require both `sourceUri` and a 64-character operator-supplied
`sourceSha256`. The API does **not** fetch source URLs or verify that declared
source hash against source bytes; it stores `sourceHashVerification` as
`operator-declared-not-fetched`. The server separately computes a canonical
`payloadSha256` over the submitted record.
H3 cell IDs are validated with h3-py and stored as stable 15-character
lowercase indexes. Timestamps require an explicit UTC offset and are
normalized to UTC at microsecond precision; higher precision is rejected,
not silently truncated.

## Required deployment configuration

- `TSM_ENVIRONMENTAL_JOURNAL_READ_DSN`: PostgreSQL role with SELECT only on
  `tsm.environmental_cell_journal`.
- `TSM_ENVIRONMENTAL_JOURNAL_WRITE_DSN`: separate PostgreSQL role with
  INSERT only on the journal table. Never reuse a migration-owner credential.
- `TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_TOKEN`: rotated service-to-service
  bearer secret, minimum 32 characters. Never put it in browser code or a
  public build.
- `TSM_ENVIRONMENTAL_JOURNAL_OPERATOR_SUBJECT`: configured operator/service
  subject recorded with each append.

After applying `database/migrations/20261128_environmental_cell_journal.sql`,
a DBA can create non-login group roles and grant the minimum permissions:

```sql
CREATE ROLE tsm_environmental_journal_reader NOLOGIN;
CREATE ROLE tsm_environmental_journal_writer NOLOGIN;
GRANT USAGE ON SCHEMA tsm TO tsm_environmental_journal_reader;
GRANT USAGE ON SCHEMA tsm TO tsm_environmental_journal_writer;
GRANT SELECT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_reader;
GRANT INSERT ON TABLE tsm.environmental_cell_journal
  TO tsm_environmental_journal_writer;
```

Grant each group role to its separately managed login role and inject those
login DSNs into the matching environment variables. The migration revokes
table privileges from PUBLIC and installs a trigger that rejects UPDATE and
DELETE. The service does not apply migrations at request time. The writer
role has no SELECT, UPDATE, DELETE or TRUNCATE privilege; the reader role has
no mutation privilege.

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
