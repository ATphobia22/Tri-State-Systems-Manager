# Free, Open-Source, Always-On Production Stack ($0/month)

Tri-State Systems Manager runs **100% live** on zero-cost, open-source-friendly infrastructure with no credit card required:

## 1. Always-On Frontend & Federated Public GIS (Already Live)
- **Hosting:** GitHub Pages (`https://atphobia22.github.io/Tri-State-Systems-Manager/`) — zero-cost global CDN, always on.
- **Basemaps & 3D Terrain:** OpenFreeMap + Carto Voyager vector tiles + AWS Mapzen Terrarium 3D DEM + GitHub Pages 3DEP terrain (`$0`, keyless).
- **Live Federal/State Feeds:** USGS OGC Water Data API (`api.waterdata.usgs.gov`), U.S. Census TIGERweb ACS2026, Indiana IGIO Building Footprints & Orthoimagery, Kentucky/Illinois GIS, and NPS NRHP (`$0`, keyless).
- **Client-Side Engineering:** SCS Curve Number Runoff + Web Crypto SHA-256 CE-C Screening Packet JSON export work directly in the browser with no backend required.

## 2. Optional Always-On Edge API (Cloudflare Workers Free Tier — Zero Cold Starts)
Provides `100,000` free requests/day with zero sleep/cold-start penalties:
```bash
cd deploy/cloudflare-worker
npx wrangler deploy
```
Then set GitHub Repository Variable `TSM_API_BASE_URL` to your `https://tsm-ce-c-edge-api.<subdomain>.workers.dev` URL so `TSM Production Build & Pages Deploy` wires `VITE_TSM_API_BASE_URL` automatically.

## 3. Optional Full Python/FastAPI Backend (Render Free Blueprint)
Deploys `Dockerfile.api` (`backend.app.main:app` with `geodetic_etl`, `hydraulics`, `provenance_ledger`, `tiles_3d`, and `reporting_typst`) using the root `render.yaml` Blueprint.

## 4. Optional Serverless PostGIS Database (Neon or Supabase Free Tier)
Apply `database/migrations/20261211_ce_c_4d_twin_core.sql` to a free Neon (`1 GB` storage, `100` CU-hrs/mo, no inactivity pause) or Supabase (`500 MB` PostGIS) database.
