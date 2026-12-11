// reporting_typst/ce_c_packet.typ
#let data = json("packet_input.json")

#set page(paper: "us-letter", margin: 0.75in, numbering: "1 / 1")
#set text(font: "Liberation Sans", size: 10pt)

#rect(fill: rgb("#0f172a"), width: 100%, inset: 12pt)[
  #text(fill: white, weight: "bold", size: 14pt)[
    TRI-STATE SYSTEMS MANAGER (TSM) — CE-C ENGINEERING EVIDENCE PACKET
  ]
  #linebreak()
  #text(fill: rgb("#fbbf24"), size: 9pt)[
    Horizontal CRS: EPSG:2966 (NAD83 Indiana West ftUS) | Vertical Datum: NAVD88 (NOAA GEOID18)
  ]
]

#v(8pt)
*Authority & Epistemic Notice:* Status = *#data.certification_state* (#data.epistemic_class).
This packet separates agency-observed records from hydraulic screening scenarios. Final regulatory
determinations (LOMA, No-Rise, 312 IAC 10) require signed Professional Engineer (PE) seal and
controlling FEMA FIRM/FIS verification.

== 1. Parcel & Structure Elevation Audit
#table(
  columns: (1fr, 1fr),
  inset: 6pt,
  [*Field*], [*Authoritative Value*],
  [Jurisdiction / County FIPS], [#data.jurisdiction (#data.county_fips)],
  [State Parcel ID / Structure ID], [#data.parcel_id / #data.structure_id],
  [Effective FIRM Panel / SFHA Zone], [#data.firm_panel / Zone #data.sfha_zone],
  [Effective Base Flood Elevation (BFE)], [#data.effective_bfe_ft ft NAVD88],
  [Lowest Adjacent Grade (LAG)], [#data.lag_ft ft NAVD88],
  [Modeled Scenario WSE], [#data.modeled_wse_ft ft NAVD88],
  [LAG vs. BFE Freeboard Delta], [#data.lag_freeboard_ft ft],
)

== 2. Earthwork Cut/Fill & Compensatory Storage (312 IAC 10-2-3)
#table(
  columns: (1fr, 1fr, 1fr),
  inset: 6pt,
  [*Excavation Cut (cu yd)*], [*Embankment Fill (cu yd)*], [*Compensatory Ratio*],
  [#data.cut_cu_yd], [#data.fill_cu_yd], [#data.compensatory_ratio x],
)

== 3. Cryptographic Merkle Provenance & PE Certification Gate
- *Artifact SHA-256:* `#data.artifact_sha256`
- *Merkle Root Hash:* `#data.merkle_root`
- *PE Responsible Charge:* #data.pe_signoff_block
