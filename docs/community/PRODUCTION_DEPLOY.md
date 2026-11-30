# Production deployment

```bash
conda install -c conda-forge pdal gdal
bash auto-3d-city-builder/pipeline/bootstrap_host.sh
```

Release gate order: apply schemas 001–004, then MUDDI and IEC CIM; verify EPSG:2966; run EPT datum preflight; generate PDAL outputs only for independently verified county projects. Current EPT manifest is quarantined, and LoD1 CityGML generation is not yet implemented, so the full regional terrain/CityGML release remains NO-GO.

A dry-run does not establish geodetic verification, hydraulic accuracy, PE certification, or CityGML generation.

CEII/PE seals outside automation.
