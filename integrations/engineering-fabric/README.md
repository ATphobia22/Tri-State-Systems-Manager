# TSM Engineering Data Fabric

## Canonical authority

The canonical TSM Engineering Model is the sole engineering authority. Each
application adapter receives a validated, content-hash-verified package and a
receipt preserving model ID/version, source identity, horizontal CRS, vertical
datum, coordinate epoch, axis order, units, provenance and solver evidence.
Adapters never rewrite the canonical model, silently reproject, convert units,
or promote visual output to engineering acceptance.

Government/survey/engineering sources -> canonical model -> validation and
SHA-256 verification -> immutable adapter receipt/package -> application
adapters -> reviewed outputs returned to TSM as new versioned evidence.

## Canonical package layout

A model package contains model.json and its relative assets directory. The
schema is contracts/engineering/canonical-engineering-model-v1.schema.json.
Every referenced asset is SHA-256 checked. Asset paths are confined to the
model directory. Source records include authority class, URI, retrieval time
and content hash. Solver records include solver/version, status, input/result
hashes and unit system. Screening evidence remains screening evidence.

## Build and export on Windows

Use Python 3.12:

    py -3.12 integrations/engineering-fabric/canonical_model.py validate .\project\model.json
    py -3.12 integrations/engineering-fabric/canonical_model.py export .\project\model.json --target blender --output .\build\blender
    py -3.12 integrations/engineering-fabric/canonical_model.py export .\project\model.json --target unity --output .\build\unity
    py -3.12 integrations/engineering-fabric/canonical_model.py export .\project\model.json --target unreal --output .\build\unreal
    py -3.12 integrations/engineering-fabric/canonical_model.py export .\project\model.json --target twinmotion --output .\build\twinmotion
    py -3.12 integrations/engineering-fabric/canonical_model.py export .\project\model.json --target mapbox --output .\build\mapbox
    py -3.12 integrations/engineering-fabric/canonical_model.py export .\project\model.json --target natron --output .\build\natron

Each export copies only verified assets and writes
tsm-adapter-receipt.json. Native applications remain separately installed and
licensed. Export success proves package integrity and contract compatibility;
it does not claim the proprietary application has launched or completed import.

## Application adapters

- Blender: adapters/blender/import_tsm_model.py imports glTF assets using bpy
  and stamps canonical model/CRS/unit metadata on the scene.
- Unity: adapters/unity/TSMCanonicalImport.cs adds a Unity Editor menu command,
  validates the receipt and confines imports to the project.
- Unreal: adapters/unreal/import_tsm_model.py uses Unreal Editor Python import
  tasks for glTF/FBX assets.
- Twinmotion: use reviewed Datasmith, IFC or glTF handoff supported by the
  installed Twinmotion release. See adapters/twinmotion/README.md.
- Mapbox: adapters/mapbox/tsm-source.ts enforces WGS84 longitude/latitude and
  RFC 7946 axis order. Reproject upstream with a recorded operation.
- Natron: use verified EXR/image/video plates with receipt sidecar. Natron is a
  compositing endpoint, not an engineering geometry authority.

## Coordinate and unit policy

No adapter infers a CRS from a project name. No adapter relabels EPSG:2966 as
NAD83(2011), changes axis order, drops vertical datum, or assumes NAVD88.
Reprojection must occur upstream as a named, versioned transformation with
grid-file hashes, software version, residuals and accuracy metadata. Units
remain explicit; no adapter silently converts them.

Mapbox GeoJSON is restricted to WGS84 geographic coordinates (RFC 7946).
Projected source data must be transformed upstream and the transformation
evidence recorded before packaging. The Mapbox adapter rejects implicit conversion and rejects any GeoJSON
receipt whose declared axis order is not longitude-latitude (RFC 7946).

## Operational acceptance

Contract tests verify adapter receipts, hashes, path confinement, format
compatibility and Mapbox CRS policy. Native application tests require the
corresponding vendor application and licensed SDK on a dedicated Windows runner.
Contract CI does not claim to have run those applications. Unity documents its
CLI as experimental; pin the installed CLI version and verify `unity --help`
and exit-code behavior on the target Windows image before relying on it in CI.
Unreal BuildGraph is invoked through `Engine\\Build\\BatchFiles\\RunUAT.bat`.
HEC-RAS must be installed from USACE and its version recorded with each solver run.

Official implementation references:
- Blender Python API: https://docs.blender.org/api/current/
- Unity CLI: https://docs.unity.com/en-us/unity-cli
- Unreal BuildGraph: https://dev.epicgames.com/documentation/en-us/unreal-engine/how-to-use-buildgraph-for-unreal-engine
- Mapbox GL JS: https://docs.mapbox.com/mapbox-gl-js/guides/
- HEC-RAS: https://www.hec.usace.army.mil/software/hec-ras/download.aspx
