# Local 3DCityDB V5 service

This Compose project provides the local PostgreSQL/PostGIS runtime for TSM
CityGML ingestion and semantic city-object storage. It is not the TSM browser
renderer and does not generate a renderable 3D Tiles package by itself.

## Requirements

- Docker Engine with the Docker Compose v2 plugin.
- A non-empty local database password supplied through \`CITYDB_PASSWORD\`.
- For air-gapped use, pre-pull the pinned images and provide any required PROJ
  transformation grids in the local runtime image or data volume before
  disconnecting from the network.

## Start the database

From this directory:

\`\`\`bash
export CITYDB_PASSWORD="$(openssl rand -base64 36)"
docker compose up -d citydb
docker compose ps
docker compose logs --follow citydb
\`\`\`

The database image is pinned to 3DCityDB 5.1.4, PostgreSQL 16, PostGIS 3.5,
Alpine, and an immutable GHCR manifest digest. The optional web-map profile is
pinned to the published 2.0.0 Alpine client release and explicitly targets
linux/amd64. TSM's primary web runtime remains its own MapLibre/Babylon-based
application; the web-map service is an opt-in compatibility utility.

The default horizontal SRID is EPSG:26916. Override it only when the incoming
dataset's declared CRS and the target database contract have been reviewed:

\`\`\`bash
export CITYDB_SRID=26916
export CITYDB_SRSNAME=urn:ogc:def:crs:EPSG::26916
docker compose up -d citydb
\`\`\`

The Compose service sets \`PROJ_NETWORK=OFF\`. It will not silently download
transformation grids at runtime. A required grid must be acquired, checksum
verified, licensed, and installed through an explicit offline provisioning
step before any transformation that needs it is run.

No vertical datum is inferred from EPSG:26916. Do not configure NAVD88,
NGVD29, ellipsoidal height, or a geoid model based solely on the horizontal
SRID. TSM's geodetic source gates remain authoritative.

## Optional compatibility web map

\`\`\`bash
docker compose --profile webmap up -d
\`\`\`

This starts the separately version-pinned legacy 3DCityDB Web Map Client on
port 8080. It is not required by the TSM primary UI and is not evidence that
the database's CityGML export or 3D Tiles pipeline is operational.

## Stop and retain data

\`\`\`bash
docker compose down
\`\`\`

The named \`citydb_data\` volume is retained. To remove the local database
contents deliberately, run \`docker compose down --volumes\`; this is
destructive and should only be done after a verified backup.

## Configuration verification

\`\`\`bash
CITYDB_PASSWORD=local-validation-only docker compose config --quiet
\`\`\`

The canonical GitHub Actions workflow
\`.github/workflows/citygml-3dtiles-contracts.yml\` validates this Compose contract,
the CityJSON candidate builder, and offline GLB package-staging tests.
