# PostGIS spatial indexes (TSM)

| Type | Use |
|------|-----|
| GiST | Default geometry — &&, ST_Intersects, KNN |
| BRIN | Huge append-only disk-ordered tiles |
| SP-GiST | Skewed point data (rare for polygons) |

```bash
psql -f schemas/001_tri_state_core.sql
psql -f schemas/002_structure_freeboard_views.sql
psql -f schemas/003_spatial_indexes.sql
psql -f schemas/004_geodetic_provenance_certification_gate.sql
psql -f schemas/muddi_asce38.sql
psql -f schemas/iec_cim.sql
```

Index-friendly filter: `geom_2966 && envelope AND ST_Intersects(geom_2966, envelope)`
