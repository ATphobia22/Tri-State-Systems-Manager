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
```

Index-friendly filter: `geom_26916 && envelope AND ST_Intersects(geom_26916, envelope)`
