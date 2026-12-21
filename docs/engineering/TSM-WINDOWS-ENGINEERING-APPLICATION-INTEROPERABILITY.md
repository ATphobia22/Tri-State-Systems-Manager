# Windows Engineering Application Interoperability and Release Matrix

**Status:** integration contract and acceptance plan; not a declaration that every third-party application is installed or production-certified.

## Platform architecture

The platform uses one authoritative data and engineering pipeline with separate application adapters. It does not attempt to force all applications to share a single proprietary project format.

```text
USGS / FEMA / NOAA / USACE / Indiana / Kentucky / Illinois
                         |
              immutable source intake
       publisher · license · effective date · SHA-256
                         |
         geospatial + geodetic normalization
    CRS · datum · epoch · units · vertical transformation
                         |
           canonical engineering data fabric
 GeoPackage · COG · STAC · CityGML · GeoJSON · LandXML · IFC
                         |
            validated engineering services
   surveying · terrain · hydrology · hydraulics · evidence
                         |
              presentation / simulation
    OGC 3D Tiles 1.1 · glTF 2.0 · time-series · BIM
                         |
        +--------+-------+--------+---------+
        |        |       |        |         |
      Blender  Unity  Unreal  Twinmotion  Natron
        |        |       |        |         |
        +--------+-------+--------+---------+
                         |
              provenance and acceptance
      source hashes · run manifests · test reports
```

The canonical engineering record is never replaced by a rendered mesh, video frame, Unity scene, Unreal level or Twinmotion project. Each presentation asset is a derived artifact with an explicit link to its source and transformation receipt.

## Five-dimensional model

The platform uses the common 5D BIM interpretation:
- **3D:** geometry, topology, terrain, assets and spatial attributes.
- **4D:** time, construction sequence, sensor observations and simulation state.
- **5D:** quantities, cost estimates, schedule-linked quantities and lifecycle accounting.

Hydraulic time-series are scientific simulation outputs and remain distinct from construction schedule and cost dimensions. A cost estimate must retain quantity source, unit, price date, geography, assumptions and confidence; a model-generated estimate is not a bid or certified estimate.

## Application integration matrix

| Application | Current repository state | Integration contract | Distribution boundary |
|---|---|---|---|
| Blender | Partial; Python validation and 3D Tiles authoring hooks exist | `bpy`, background scripting, GLB/glTF, asset receipts | GPL application remains separately installed |
| Unity | Partial; fail-closed MCP policy gateway exists | Unity C# Editor APIs and current Unity CLI `unity mcp` | Unity Hub and Unity EULA remain external |
| Mapbox | Optional external adapter; core web map uses MapLibre | Mapbox GL JS only when operator configures token; MapLibre remains offline default | Mapbox services require account token and service terms |
| Natron | Optional post-production documentation | NatronRenderer, Python, OpenFX, EXR and OCIO | GPL application remains a separate process |
| Unreal Engine | Partial native project, Cesium and authoring scripts | C++/Blueprint, editor-only Python, Datasmith, OGC 3D Tiles | Epic EULA; native Shipping acceptance still required |
| Twinmotion | External presentation workflow | Datasmith file import and supported Direct Link pairs | Epic EULA and vendor installation |

The machine-readable source of truth is `config/engineering-applications.json`. The validator `scripts/ci/validate-engineering-application-matrix.mjs` prevents the matrix from silently promoting an external or partial integration to production status.

## Interoperability formats

- **OGC 3D Tiles 1.1:** hierarchical streaming of large 3D content. It is a presentation/transport standard, not a geodetic authority or a hydraulic solver.
- **CityGML 3.0:** semantic city/regional model for buildings, terrain, water bodies, vegetation and infrastructure. Keep semantic feature identity separate from optimized render meshes.
- **glTF 2.0 / GLB:** renderable geometry/material/animation exchange. It does not preserve every civil/BIM semantic or survey datum contract by itself.
- **OGC API – Features:** web discovery and feature query. Core Part 1 uses WGS 84 longitude/latitude; other CRS support is specified separately.
- **GeoPackage / COG / STAC:** local spatial database, raster delivery and asset catalog.
- **LandXML / IFC:** survey/civil and BIM exchange. Each importer/exporter must be tested against the actual version and profile; a filename extension is not proof of semantic fidelity.

## Government data and geodetic rules

1. **USGS 3DEP:** inspect each raster header and metadata. Product resolution, projection, horizontal datum and vertical datum vary. Never assume that every 3DEP DEM uses the same CRS.
2. **USGS 3DHP:** retain product and acquisition version. 3DHP is replacing NHD, WBD and NHDPlus HR; do not mix legacy hydrography and 3DHP as if they were a single release.
3. **FEMA NFHL:** preserve DFIRM ID, panel, effective date, LOMR status and source release. Effective map zones are regulatory map records, not a replacement for site-specific hydraulic analysis.
4. **USACE National Levee Database:** treat inventory records as levee inventory data, not as a certification or hydraulic performance result.
5. **NGS GEOID18:** its stated intended reference is NAD83(2011), epoch 2010.00, producing orthometric heights consistent with NAVD88 in its coverage. Keep experimental modernization outputs separate from operational layers.

The authoritative reference policy and source links are machine-readable in `config/engineering-applications.json`.

## AI and MCP boundary

- MCP is the external tool interoperability protocol; UACP remains the internal TSM capability, evidence and policy contract.
- The TSM MCP provider negotiates modern stateless MCP 2026-07-28 and legacy 2025-11-25.
- Unity writes, imports, build/publish operations and filesystem modifications remain approval-gated.
- Tool descriptions and model outputs are untrusted input. Tool discovery does not confer permission to execute.
- The optional FerryLLM gateway is local-only by default. API keys are environment variables, not repository settings.
- The optional `llm` CLI is a workflow utility, not a trusted engineering solver.

## Windows installation boundaries

The TSM installer may install and verify TSM-owned runtime components. It must not silently bundle or install licensed third-party products. Blender and Natron are GPL applications; Unity, Mapbox-hosted services, Unreal Engine and Twinmotion have their own distribution, account or EULA conditions. Each is installed through its vendor-supported path after operator consent.

The optional LLM toolchain script installs FerryLLM and the Simon Willison `llm` CLI only when explicitly requested. It does not install the six visual applications, create provider keys, start listeners or issue signing certificates.

## Acceptance gates before production designation

1. A clean Windows 11 x64 machine installs the TSM package without developer tools present.
2. The online installer verifies publisher signature, SHA-256, version, dependencies, rollback and uninstall behavior.
3. The offline runtime starts with network access disabled and has a complete local dependency closure.
4. Each application adapter runs a read-only discovery/health operation before any write capability is enabled.
5. Each format round trip has geometry, topology, metadata, CRS, vertical datum and unit checks.
6. Unreal Shipping build and clean-host launch are independently verified.
7. Twinmotion Datasmith import and Natron render are operator-accepted presentation workflows, not hidden engineering dependencies.
8. No production status is assigned until its specific test evidence, machine manifest and artifact hashes are attached.

## Primary references

- OGC 3D Tiles 1.1: https://www.ogc.org/standards/3dtiles/
- OGC CityGML 3.0: https://www.ogc.org/standards/citygml/
- OGC API Features: https://www.ogc.org/standards/ogcapi-features/
- USGS 3DEP standards: https://www.usgs.gov/ngp-standards-and-specifications/3d-elevation-program-standards-and-specifications
- USGS 3DHP: https://www.usgs.gov/3d-hydrography-program/about
- FEMA NFHL: https://www.fema.gov/flood-maps/national-flood-hazard-layer
- USACE National Levee Database: https://nld.sec.usace.army.mil/data-services/services/
- NGS GEOID18: https://www.ngs.noaa.gov/GEOID/GEOID18/
- Blender Python API: https://docs.blender.org/api/current/info_overview.html
- Unity CLI MCP migration: https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli
- Mapbox GL JS: https://docs.mapbox.com/mapbox-gl-js/guides/
- Natron command line: https://natron.readthedocs.io/en/rb-2.6/devel/commandline.html
- Unreal Python Editor scripting: https://dev.epicgames.com/documentation/unreal-engine/scripting-the-unreal-editor-using-python
- Twinmotion Datasmith: https://dev.epicgames.com/documentation/en-us/twinmotion/datasmith-exporter-plugins-overview
