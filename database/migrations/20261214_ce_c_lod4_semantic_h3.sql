BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- CityGML LOD4 GML-ID Extruded Structures + Octree Morton Chunking + HLOD Geometric Error
CREATE TABLE IF NOT EXISTS tsm_twin.lod4_gml_buildings (
    building_uid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    gml_id TEXT NOT NULL UNIQUE,
    structure_uid UUID REFERENCES tsm_twin.structures(structure_uid),
    lod_level SMALLINT NOT NULL CHECK (lod_level BETWEEN 1 AND 4),
    h3_res10 VARCHAR(16) NOT NULL,
    octree_morton_key BIGINT NOT NULL,
    geom geometry(PolyhedralSurfaceZ, 2966) NOT NULL,
    geometric_error_m NUMERIC(8, 3) NOT NULL DEFAULT 0.500,
    texture_atlas_uri TEXT,
    openings_json JSONB NOT NULL DEFAULT '[]'::JSONB,
    provenance_id UUID NOT NULL REFERENCES tsm_twin.provenance_artifacts(artifact_id),
    updated_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lod4_gml_geom ON tsm_twin.lod4_gml_buildings USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_lod4_gml_h3 ON tsm_twin.lod4_gml_buildings (h3_res10);
CREATE INDEX IF NOT EXISTS idx_lod4_gml_morton ON tsm_twin.lod4_gml_buildings (octree_morton_key);

-- 4-Tier Loop Semantic Code & Data-Fabric Index Table
CREATE TABLE IF NOT EXISTS tsm_twin.semantic_fabric_index (
    doc_id TEXT PRIMARY KEY,
    record_kind TEXT NOT NULL CHECK (
        record_kind IN ('GML_LOD4_STRUCTURE', 'DATA_FABRIC_SOURCE', 'SHADER_PROGRAM', 'POSTGIS_MIGRATION', 'HYDRAULIC_GAGE')
    ),
    title TEXT NOT NULL,
    gml_id TEXT,
    h3_res10 VARCHAR(16),
    horizontal_epsg INTEGER NOT NULL CHECK (horizontal_epsg = 2966),
    vertical_datum TEXT NOT NULL CHECK (vertical_datum = 'NAVD88'),
    geoid_model TEXT NOT NULL CHECK (geoid_model = 'GEOID18'),
    provenance_sha256 CHAR(64) NOT NULL,
    source_path TEXT NOT NULL,
    tags TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    summary TEXT NOT NULL,
    search_tsv TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(gml_id, '') || ' ' || coalesce(summary, ''))
    ) STORED
);

CREATE INDEX IF NOT EXISTS idx_semantic_fabric_tsv ON tsm_twin.semantic_fabric_index USING GIN (search_tsv);
CREATE INDEX IF NOT EXISTS idx_semantic_fabric_h3 ON tsm_twin.semantic_fabric_index (h3_res10);

-- Deterministic Merkle-Anchored Rollback Checkpoints
CREATE TABLE IF NOT EXISTS tsm_twin.deterministic_rollback_checkpoints (
    sequence_num INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    state_sha256 CHAR(64) NOT NULL,
    previous_checkpoint_sha256 CHAR(64) NOT NULL,
    checkpoint_sha256 CHAR(64) NOT NULL UNIQUE,
    merkle_root_hash CHAR(64) NOT NULL,
    state_payload JSONB NOT NULL,
    committed_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;
