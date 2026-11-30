# Production deployment

```bash
conda install -c conda-forge pdal gdal
bash auto-3d-city-builder/pipeline/bootstrap_host.sh
```

Runs: fabrics → EPT verify → 15 county PDAL → citydb SRID 2966 → schemas 001–004 → CityGML import → gates.

Dry-run (no pdal/docker): `bash auto-3d-city-builder/pipeline/deploy_tri_state_path.sh`

CEII/PE seals outside automation.
