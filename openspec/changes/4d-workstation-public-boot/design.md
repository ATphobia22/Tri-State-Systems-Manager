# Design

The workstation is a public presentation composition over existing TSM capabilities.

- The `/workstation` route is eagerly imported because it is the Pages default; its stylesheet is also included in the eager entry CSS to avoid the previously observed Vite hashed-CSS preload failure. MapLibre remains the primary map authority. The eight-county boundary overlay uses the existing engineering-eight FIPS scope and the official Census TIGERweb ACS2026 county layer 82. It is fetched only after user action, and the complete set is displayed only after all eight responses pass GEOID and WGS84 geometry checks.
- MapLibre observes its actual container with ResizeObserver and retains a window-resize fallback. Observer/listener teardown is tied to map disposal.
- Scene-hour control changes lighting only. Historical flood records remain a separate source-dated panel.
- The runoff workbench accepts user-entered Curve Number, watershed area, rainfall depth, and event duration, then calls the existing SCS CN implementation. Results are MODELED/DERIVED and explicitly not routed or calibrated.
- The static Pages river reader remains the default. The server-backed RiverGaugeBoard is shown only when a TSM API origin is configured.
- Release evidence is loaded from deployed 3d-tiles/tileset.json and cesium-release-receipt.json. Count ratios are labeled as counts, not spatial coverage or identity reconciliation. Receipt SHA-256 comparison is an integrity check, not a signature.
- Production acceptance must exercise the built artifact in headed Chrome from the Pages root, confirm the router reaches the workstation, and confirm the MapLibre canvas resizes.
