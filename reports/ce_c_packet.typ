#set page(paper: "us-letter", margin: (x: 0.68in, y: 0.62in))
#set text(font: "Libertinus Serif", size: 9.5pt)
#set par(leading: 0.62em, spacing: 0.55em)
#set heading(numbering: "1.")
#show heading.where(level: 1): set text(size: 15pt, weight: "bold")
#show heading.where(level: 2): set text(size: 11pt, weight: "bold")

#align(center)[
  #text(size: 19pt, weight: "bold")[Tri-State Systems Manager]
  #text(size: 14pt, weight: "bold")[Civil & Geodetic Digital Twin Evidence Packet]
  #text(size: 10pt)[Posey County, Indiana — Release Readiness Snapshot]
  #v(4pt)
  #text(fill: red, weight: "bold", size: 12pt)[ENGINEERING REVIEW DRAFT — NOT CERTIFIED]
  #text(size: 8pt)[Evidence cutoff: 2026-11-29 17:25 UTC]
]

#block(stroke: 0.8pt + red, inset: 8pt, radius: 3pt)[
  **Purpose and limitations.** This packet consolidates observed repository, build, source-acquisition, and test evidence. It is not a professional engineering opinion, survey, hydraulic analysis, Elevation Certificate, LOMA determination, design submittal, regulatory approval, or safety warning. No licensed Professional Engineer or surveyor has signed or certified this packet. A hash proves byte integrity, not source authenticity, measurement accuracy, calibration, or professional acceptance.
]

== Release identity

#table(
  columns: (1.25fr, 2.6fr),
  inset: 5pt,
  stroke: 0.4pt,
  [Repository], [`ATphobia22/Tri-State-Systems-Manager`],
  [Main commit], [`03775a970a96b2ec1594a5f259ac2d47150cf98d`],
  [Production deployment], [#link("https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901221")[GitHub Actions run #46133901221] — successful],
  [Offline Windows runtime], [#link("https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901347")[run #46133901347] — successful build/package],
  [Offline Linux runtime], [#link("https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901223")[run #46133901223] — successful build/package],
)

== Building inventory and 3D coverage

The official Posey IGIO source inventory in the latest reviewed building pipeline contains 23,082 footprint identities. The latest #756 build processed the full identity list but did not meet the source-derived height acceptance gate.

#table(
  columns: (2.1fr, 0.8fr, 1.7fr),
  inset: 5pt,
  stroke: 0.4pt,
  [Evidence class], [Count], [Interpretation],
  [OBSERVED — 3DEP EPT Class 6], [11,826], [LiDAR building-class returns],
  [DERIVED — Indiana 2020 COPC Class 1], [8,688], [LiDAR-derived elevated returns; not OBSERVED],
  [UNAVAILABLE], [2,568], [No accepted source-derived height],
  [Total source identities], [23,082], [Inventory reconciled for this run],
)

The strict build gate reported 20,514/23,082 height-linked features and failed closed. It did not fabricate missing heights. The adjacent-tile recovery step examined 247 source tiles and recovered 538 of 682 candidate buildings; 144 candidates remained unavailable at that recovery stage. The final 2,568 unresolved records include 2,266 tree-confounded roof-return cases, 269 insufficient-ground-return cases, 23 insufficient-roof-return cases, and 10 multipart-part-incomplete cases.

Separate terrain sampling in the same run reported 246 DEM_SAMPLED and 22,836 DEM_UNAVAILABLE. This describes the sampled raster pipeline and must not be interpreted as proof that real-world terrain is absent.

The 30-building visualization sample is explicitly non-engineering and not publication eligible. Its 30 heights are OBSERVED, but its robust point-cloud spread indicator ranged from 0.549 m to 3.306 m; that statistic is not survey accuracy or a confidence interval. All 30 sample placements remained vertically unverified.

== Live source and observation evidence

The 2026-11-29 government-data snapshot contains metadata for FEMA NFHL, NOAA weather-point metadata, and USGS 3DEP. All three source manifests are marked `UNVERIFIED`. The snapshot is metadata discovery evidence, not accepted raster, parcel, floodplain, or meteorological forcing ingestion.

The Ohio–Wabash observation artifact contains 66 samples across USGS stations 03322000, 03377500, and 03378500. The inspected 03378500 observations use parameter code `00065`, unit `ft`, and provisional approval status. Parameter 00065 is station gage height, not NAVD88 water-surface elevation. The event projection receipt verifies 66 appended events; it does not prove a valid station gage-zero conversion, a calibrated hydraulic boundary, or a modeled water surface.

== Hydraulic execution and datum controls

The current `run_all.py` path is a planning-manifest emitter, not a solver runner. The HEC-RAS/ras2fim and HydroMT/SFINCS stages are marked BLOCKED until actual execution adapters, model files, boundary conditions, calibration evidence, and validation runs exist. No solver-derived WSE, depth, velocity, hydrograph, freeboard, or inundation extent is asserted by this packet.

Station gage heights, site altitudes, gage-zero conversions, discharge, and NAVD88 WSE are distinct quantities. A station altitude must not be substituted for a gage-zero offset. Ohio River Datum channel surveys must not be silently transformed to NAVD88 without a verified transformation. Unknown or mismatched CRS, vertical datum, units, and epoch remain fail-closed.

== Provenance and release integrity

The repository includes an RFC 9162-style SHA-256 Merkle evidence implementation and passing unit tests for deterministic manifests, inclusion proofs, path traversal, symlink rejection, and tamper detection. PR #762's build-and-test job passed the Merkle evidence and transparency-log tests.

The main release receipt records 14,040 manifested files and 335,070,109 total asset bytes. Its build classification is byte-integrity-only. A separate publication receipt reports eight remote samples matching the build receipt, with `NOT_ALL_PUBLISHED_FILES_DOWNLOADED`. Full byte-for-byte remote verification of all 14,040 files has not been completed. The receipt explicitly reports survey accuracy false and regulatory acceptance false.

== Persistence and desktop builds

PR #762 completed its Windows MSI/NSIS, Linux AppImage/DEB, macOS DMG, and artifact-integrity jobs successfully. These are candidate PR artifacts and have not been merged or published as a production release. Their build success is not a clean-machine network-disabled test of the full regional dataset.

The main Windows offline runtime packaging workflow also completed successfully. The existing desktop README explicitly limits its claim: the renderer's network filter does not constrain the API child process. A formal no-egress air-gap acceptance test has not been demonstrated.

== Open release blockers

- PR #763's database writer capability requires semantic H3 validation at the database boundary. Stacked PR #765 is still under PostgreSQL regression investigation; its test suite currently reports a false negative for a valid H3 cell. Do not merge either PR until the valid-cell regression is fixed and independent security review passes.
- The 2,568 unresolved Posey building heights prevent full countywide 3D building acceptance.
- Complete regional building and terrain coverage, verified vertical placement, and independent 3D Tiles publication verification remain open.
- No calibrated HEC-RAS/SFINCS model execution or independent hydraulic benchmark is established.
- A compiled Typst packet is an evidence summary only; it cannot confer certification.
- A clean, network-disabled Windows runtime test and tested rollback have not been performed.
- Independent qualified human engineering review and any required regulatory review remain outstanding.

== Required human review

This packet is unsigned. The qualified reviewer must independently inspect the original source records, coordinate and vertical-datum transformations, LiDAR and terrain coverage, model inputs and solver outputs, uncertainty, provenance, and applicable engineering standards. The reviewer must determine whether the evidence is sufficient for any proposed engineering use. No automated workflow may change this packet's status to certified.

#align(center)[
  #v(10pt)
  #line(length: 100%)
  #text(size: 8pt, fill: gray)[Generated from repository and CI evidence. No professional certification or regulatory acceptance is represented.]
]
