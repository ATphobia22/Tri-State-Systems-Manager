# Public 4D workstation boot and evidence surfaces

## Why

The Pages build currently redirects the public root to the existing Atlas, but its deploy smoke test proves HTML and static assets rather than the complete workstation boot path. The existing Atlas already contains the core MapLibre and public river-reading capabilities; the production change should compose those real capabilities instead of introducing a disconnected demo.

## Scope

- Add a Pages-first 4D workstation route that reuses the existing MapLibre digital-twin component, public USGS reader, historical flood records, and SCS runoff method.
- Show the eight engineering counties from the committed Census boundary contract and load exact TIGERweb county polygons only after an explicit user action.
- Add responsive map-container resize handling.
- Read public building inventory status from the deployed 3D Tiles metadata and verify the downloadable build receipt against its SHA-256 sidecar.
- Route the Pages root to the workstation and add headed-browser boot/resize acceptance to the production Pages workflow.

## Non-goals

- No fabricated gauge, rainfall, runoff, terrain, or county geometry.
- No claim that county scope implies complete source coverage.
- No conversion of gage height to NAVD88.
- No regulatory determination, engineering certification, or automatic human approval.
- No replacement of existing Atlas, Cesium, solver, or evidence services.
