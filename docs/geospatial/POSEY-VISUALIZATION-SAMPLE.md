# Posey source-linked visualization sample

**Status:** implementation and CI validation in progress. This document describes a bounded visualization artifact, not countywide acceptance.

## Purpose and boundary

The building-height pipeline must remain fail-closed for the full Posey inventory. The current source-derived acceptance step still requires every live official footprint to have an eligible OBSERVED or DERIVED height. A failed full-inventory gate is not relaxed by this sample path.

A separate 30-building LOD1 sample allows the team to produce and structurally validate a small real 3D Tiles 1.1 artifact from the subset that already has source-linked roof and ground measurements. The sample is not a completeness estimate, survey result, engineering product, regulatory determination, or public deployment.

## Source and selection contract

The workflow obtains the official live IGIO inventory and its sorted OBJECTID digest, then reads the merged EPT/COPC feature set. The sample selector verifies:

- complete source identity, exact live inventory count, unique integer OBJECTIDs, and the official sorted-ID SHA-256;
- lidarHeightStatus=OK and heightProvenance exactly OBSERVED or DERIVED;
- finite positive height no greater than 328 ft, explicit NAVD88 and US survey-foot metadata, official source URL and method, and a finite non-negative robust point-cloud spread indicator plus HIGH/MEDIUM/LOW evidence class;
- a NAVD88 ground elevation with explicit units, either from the same LiDAR record or a datum-declared DEM join;
- Polygon or MultiPolygon source footprint geometry.

Selection is deterministic: eligible features are ordered by IGIO OBJECTID and the first 30 are selected. The original merged inventory is not modified. DEFAULT, OVERTURE, estimated, missing, invalid, or datum-unknown records are excluded; no synthetic height is generated.

## Outputs and integrity

The GitHub Actions job writes:

- posey-buildings-sample.geojson — selected source records without height substitution;
- source-inventory-receipt.json — full inventory and merged-source hashes, selected OBJECTIDs and digest, observed/derived counts, and excluded-reason counts;
- tiles/tileset.json, 30 GLBs, tiles/manifest.json, and tiles/SHA256SUMS;
- validation.json and receipts.sha256. The receipt manifest uses paths relative to the artifact root; after extraction, run `sha256sum -c receipts.sha256` from that directory. CI runner temporary paths must never be embedded in a distributable receipt.

The existing deterministic LOD1 builder emits the 3D Tiles 1.1/glTF 2.0 geometry. The seal step independently compares tile OBJECTIDs and per-tile height provenance to the sample receipt, carries each building's robust point-cloud spread indicator and confidence into tile metadata, rejects estimated fallback heights, records the full inventory count separately from the sample count, sets sourceObjectIdsReconciled=false, and recomputes hashes. The spread indicator is not survey accuracy or a confidence interval. The Python 3D Tiles validator checks references, GLB container integrity, identity counts, and exact SHA-256 coverage.

If the builder cannot generate all 30 selected records, or if identity, provenance, or structural validation fails, the sample step fails and the incomplete artifact is retained only as diagnostic evidence when available.

## Authority and geodetic limitations

The tileset and manifest are explicitly marked:

- authorityClass=DERIVED;
- visualizationOnly=true;
- engineeringUse=false;
- regulatoryUse=false;
- publicationEligible=false;
- scientificAcceptanceEligible=false;
- humanReviewStatus=NOT_REVIEWED.

Where a feature has no source-declared GEOID18 separation, the builder records NAVD88_AS_ELLIPSOID_UNVERIFIED_PREVIEW. That is an unverified display placement, not an approved NAVD88-to-ECEF transformation. The sample is LOD1 only; it does not claim LOD2 roof reconstruction, authentic facade textures, KTX2/Draco optimization, full county coverage, hardware frame-time performance, or engineering accuracy.

## Reproduction

Run the unit contract and then the same bounded build steps used by CI:

    python3 -m unittest scripts.geospatial.test_prepare_building_visualization_sample -v

    python3 scripts/geospatial/prepare_building_visualization_sample.py \
      --input /path/to/posey-buildings-height-merged.geojson \
      --source-inventory /path/to/posey-official-source-inventory.json \
      --output /tmp/posey-preview/posey-buildings-sample.geojson \
      --receipt /tmp/posey-preview/source-inventory-receipt.json \
      --expected-inventory-count <live-official-count> \
      --sample-size 30

    python3 scripts/geospatial/build-building-3d-tiles.py \
      --geojson /tmp/posey-preview/posey-buildings-sample.geojson \
      --out-dir /tmp/posey-preview/tiles \
      --expected-buildings 30 \
      --allow-partial-informational

    python3 scripts/geospatial/prepare_building_visualization_sample.py \
      --seal-tiles-dir /tmp/posey-preview/tiles \
      --receipt /tmp/posey-preview/source-inventory-receipt.json

    python3 scripts/geospatial/validate-building-3d-tiles.py \
      --tileset /tmp/posey-preview/tiles/tileset.json \
      --tiles-dir /tmp/posey-preview/tiles \
      --expected-buildings 30 \
      --expected-glbs 30

    (cd /tmp/posey-preview && sha256sum source-inventory-receipt.json validation.json > receipts.sha256)
    (cd /tmp/posey-preview && sha256sum -c receipts.sha256)

The CI artifact is retained for 90 days. It is not automatically copied to Google Drive or promoted to the public Pages deployment. Promotion requires a separately reviewed, full-inventory acceptance path and independent publication checks.

## Remaining acceptance

This sample does not close the Posey building gate. The complete source inventory still needs 100% per-ID accounting, measured/derived provenance and uncertainty for each accepted height, independently verified geodetic placement, LOD2 roof evidence where claimed, and complete 3D Tiles/GLB integrity. The full-inventory gate must remain red while any source IDs or required height evidence remain unresolved.
