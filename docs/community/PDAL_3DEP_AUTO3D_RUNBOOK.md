# PDAL 3DEP → Auto-3D LoD1/2

## Geodetic release gate

The Posey EPT endpoint has previously returned HTTP 200. Endpoint availability is **not** proof of source CRS, vertical datum, GEOID model, or valid transformed elevations. The current county manifest deliberately marks the EPT source as **QUARANTINED / UNVERIFIED** because source-side horizontal/vertical CRS metadata, GEOID18 evidence, and source digests have not yet been recorded.

Do not run the PDAL pipelines directly or use their outputs for parcel elevations, BFE/LAG/freeboard, flood determinations, or certified engineering reports until this command passes:

```bash
python3 geodetic_etl/verify_ept.py --manifest data/counties/tri_state_counties.json --fips 18129
```

A successful preflight requires:
- EPT metadata declares EPSG:3857 horizontal and EPSG:5703 NAVD88 vertical coordinates
- independently verified source metadata declares NAVD88 using GEOID18
- source metadata, EPT JSON, and vertical-reference evidence have recorded SHA-256 digests
- the vertical-reference verification state is explicitly approved

HTTP 200 alone never unlocks the pipeline. Missing metadata, mismatched EPSG, non-GEOID18 vertical reference, or missing digests leave the source quarantined.

## Controlled execution

After the geodetic preflight passes and the certified/verified source evidence is committed to the manifest, run:

```bash
bash auto-3d-city-builder/pipeline/run_pdal_then_citygml.sh
```

The PDAL stages use the compound source and target CRS contracts:
- Source: `EPSG:3857+5703`
- Target: `EPSG:2966+5703` (NAD83 / Indiana West State Plane (US survey feet) + NAVD88)

The CityGML import stage requires an actual measured/provenance-backed `data/citygml/posey_lod1.gml`. There is no sample-GML or synthetic geometry fallback. The current repository does not yet provide a complete IFC/footprint-to-LoD1 CityGML generator; the import workflow therefore fails closed if that artifact is absent.

LoD3 openings require independently surveyed MLS/IFC data. No LoD3 or regulatory certification is implied by this airborne LiDAR workflow.
