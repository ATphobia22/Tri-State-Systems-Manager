# TSM Engineering Knowledge Base and Certification-Support Framework

Document ID: TSM-ENG-KB-001  
Status: Controlled draft / engineering-assistance framework  
Scope: Tri-State Systems Manager, Posey County first, then approved Ohio/Wabash corridor and regional expansion  
Last reviewed: 2026-11-30

## 1. Purpose and authority boundary

This knowledge base is the controlled index for engineering methods, scientific models, source authorities, design workflows, verification procedures, and records needed to develop and operate TSM. It supports qualified engineers and technical staff in researching, calculating, modeling, drafting, reviewing, and tracing engineering work.

It is not a professional engineering license, certification, authority-having-jurisdiction approval, survey certification, or substitute for legal advice. AI-generated content, code, calculations, maps, simulations, model outputs, and draft drawings must never be represented as sealed, certified, approved-for-construction, or regulatory determinations unless the required authorized human process has actually occurred.

Lifecycle states:
- RESEARCH: source/applicability not yet reviewed; exploration only.
- DRAFT: preliminary method, model, drawing, or calculation; internal review only.
- TECHNICALLY_CHECKED: reproducible checks passed; independent discipline review remains required.
- PE_REVIEW_PENDING: complete package awaiting licensed responsible charge and review.
- AUTHORIZED_ISSUE: required human authorization and issue controls recorded for a defined purpose.
- SUPERSEDED: replaced by a later controlled revision; historical record only.
- REJECTED: invalid, unsafe, unsupported, or nonconforming; quarantine.

Never infer lifecycle state from CI, a successful software run, visualization quality, or a signature image.

## 2. Evidence classes and record model

Every knowledge record needs a stable ID, title, discipline, version, claim/method, equations, source authority, source URL/document ID, edition/revision/date, retrieval date, content hash when captured, classification, jurisdiction, asset type, intended use, inputs, units, CRS/realization/epoch/vertical datum, assumptions, limitations, uncertainty, implementation path, dependency/version, executable command, tests, independent validation, reviewer role, approval authority, effective date, and supersession relationship.

Keep evidence classes distinct:
1. OBSERVED — measurement with instrument, method, time, operator, datum, and quality metadata.
2. AUTHORITATIVE_PUBLISHED — government/owner-published record with publication/version metadata.
3. DERIVED — deterministic transformation/calculation from identified inputs.
4. ESTIMATED — inference with method and uncertainty; never promote silently to observed.
5. SIMULATED — scenario output with model, solver, parameters, and run provenance.
6. ILLUSTRATIVE — visualization or approximate geometry without engineering authority.
7. UNKNOWN / UNAVAILABLE / QUARANTINED — do not replace with zero, plausible defaults, or synthetic production data.

Report completeness, positional accuracy, attribute accuracy, logical consistency, temporal quality, lineage, resolution, uncertainty, and fitness for each stated use. Accuracy statements identify tested quantity, reference/check data, sample size/distribution, statistic, confidence interpretation, units, and limitations. Resolution, precision, accuracy, and completeness are not interchangeable.

## 3. Engineering authority hierarchy

Determine the actual governing requirement:
1. Applicable statute, regulation, permit, court order, or binding authority decision.
2. Project owner's adopted criteria, contract, scope, and design basis.
3. Adopted state/local building, drainage, floodplain, transportation, utility, and construction codes.
4. Agency specifications incorporated by acquisition contract or permit.
5. Current agency manuals and technical guidance.
6. Applicable consensus standards and professional practice.
7. Peer-reviewed research and validated methods.
8. Internal TSM implementation policies.

This is a research sequence, not a legal conflict rule. Preserve conflicting requirements and escalate to the responsible authority; do not silently select one.

Each work package identifies owner, jurisdiction, permitting authority, adopted edition, project criteria, required submittals, licensed disciplines, independent reviewer, and final signatory.

## 4. Core technical disciplines

### 4.1 Geodesy, survey control, and vertical datum

TSM's configured project frame is EPSG:2966 (NAD83 / Indiana West, US survey foot), with NAVD88 as target vertical reference. This is a project configuration, not permission to transform every source automatically.

Require source horizontal CRS and WKT/PROJJSON, realization, coordinate reference epoch where applicable, observation date separately, axis order, units, vertical datum, geoid model, height type, source, grids, transformation software/version, local error, and independent checks.

GEOID18 is intended for NAD83(2011) epoch 2010.00 ellipsoid heights and NAVD88 orthometric heights in CONUS. It is not directly compatible with ellipsoid heights from other NAD83 realizations, WGS84, or ITRF. NGS warns GEOID18 has no real value over large water bodies such as the Great Lakes because of extrapolation beyond controlling GPS-on-benchmark observations. Do not apply it to river/water surfaces or assume local suitability without geodetic evidence. NGS reports a 1.27 cm standard deviation for the GEOID18 fit to the CONUS benchmarks used in its model; this is not total orthometric-height accuracy. NGS explicitly excludes NAVD88 and underlying gravimetric-model errors from the grid uncertainty, recommends considering ellipsoid-height uncertainty, and says model uncertainty is not a substitute for observing at least two valid NAVD88 benchmarks.

NCAT supports specified coordinate conversion and NADCON/VERTCON transformations with local error estimates; it does not currently convert ellipsoid heights to orthometric heights. Use the appropriate NGS geoid workflow for that operation. HTDP is for appropriate time-dependent/global-frame work and must not be used to transform between NAD83 realizations. Verify NGS operational status and grids at each release.

Unknown/mismatched vertical datum, unknown units, missing grids, unsupported region, or failed transformations require rejection/quarantine. Raster resampling is not datum transformation. Never double-convert an already orthometric NAVD88 height.

### 4.2 LiDAR, terrain, and bathymetry

Use the USGS Lidar Base Specification edition governing the acquisition; current USGS reference identifies LBS 2025 rev. A (June 10, 2025). Record the contractual edition for historical projects.

Retain project/work-unit identity, AOI/buffer, acquisition date, sensor, point format/version, returns, density/spacing, classification, withheld/overlap flags, horizontal/vertical CRS, datum, geoid, units, LAS WKT/EVLR, checkpoints, survey methods, accuracy report, land-cover classes, NVA/VVA statistics, processing history, breaklines, voids, interpolation, hydro-flattening, raw checksums, and lineage. LBS 2025 rev. A specifies LAS 1.4-R15 point record formats 6–10 and CONUS NAD83(2011) epoch 2010.00 / NAVD88 / GEOID18 unless a different reference is agreed and specified. Verify the exact QL requirements in the edition applicable to each collection.

A QL label does not establish local suitability for bridge decks, channel beds, culvert inverts, roofs, or design surfaces. Ordinary bare-earth DEM is not bathymetry. Water and submerged channels require suitable bathymetric/topobathymetric evidence. Retain raw points and independently validate classification and terrain.

### 4.3 Floodplain and hydraulic/hydrologic modeling

Keep effective FEMA FIRM/FIS/NFHL, preliminary/pending FEMA products, local studies, observed water levels, and TSM scenarios separate. Record panel/study IDs, effective dates, status, datum, source scale, LOMR identifiers, and download time.

For HEC-RAS/HEC-HMS/SWMM/MODFLOW workflows preserve model purpose/domain/dimensionality, solver/version, terrain, mesh, breaklines, structures, roughness, hydrology, boundaries, initial conditions, calibration observations, independent validation observations, parameter ranges, sensitivity runs, convergence, stability, mass balance, timestep, mesh-resolution checks, warnings, residuals, native project, outputs, manifests, and checksums.

USACE verification/validation evidence tests software against analytical, laboratory, and observed cases; it does not validate a specific TSM geometry, roughness, boundary condition, discharge, structure, or floodplain conclusion. Calibrate with documented observations where suitable and validate independently where feasible. Quantify input, parameter, numerical, boundary, and structural uncertainty. A successful solver exit is not proof of physical correctness or regulatory acceptance.

Keep WSE, terrain elevation, depth, velocity, discharge, BFE, LAG, LFE, freeboard, and scour quantities distinct. Derive depth only from compatible vertical surfaces and epochs. Do not label BFE minus LAG/LFE as freeboard without a defined engineering context.

### 4.4 Civil, transportation, structures, drainage, and geotechnical work

Before modeling a road, bridge, culvert, levee, berm, drainage asset, utility, or foundation, define asset owner, jurisdiction, stable ID, survey/control basis, design life, load cases, hydrology, geotechnical evidence, material properties, inspection condition, and adopted criteria.

For bridges/culverts capture opening geometry, inverts, skew, roadway/embankment, approach, headwater/tailwater, debris, sediment/bed material, contraction, local scour, long-term degradation/aggradation, migration, countermeasures, inspection observations, and uncertainty. Apply current FHWA HDS/HEC guidance and owner/DOT criteria.

Do not infer buried utilities, foundation depths, culvert inverts, soil parameters, structural capacities, or roof heights from visual appearance, parcel attributes, low-resolution DEMs, or nearby observations. Unknown stays unknown.

### 4.5 Building and infrastructure digital representation

Each feature needs stable identity, source identity, geometry/semantic level, temporal validity, confidence, lineage, and intended-use restrictions. Use CityGML 3.0 semantic modeling where applicable, 3DCityDB v5 where compatible, and OGC 3D Tiles 1.1 for streamed visualization.

LOD describes geometry detail, not evidence quality. Photorealistic facade is not a survey; procedural mass is not an as-built. Separate observed, source-derived, estimated, and illustrative geometry. Preserve source and processing chain for each tile.

### 4.6 Interoperability and software supply chain

Use OGC API—Features with only implemented and tested conformance classes. Core geometry defaults to WGS 84 longitude/latitude; other CRS behavior requires applicable parts/extensions. Transport height or ECEF is not automatically NAVD88.

Use CityGML 3.0 semantic concepts and OGC 3D Tiles 1.1 streaming with stable feature IDs, metadata, geometric-error policy, bounding volumes, and validated content references. Preserve original geometry and semantics alongside optimized GLB/3D Tiles.

Use NIST SSDF 1.1 as a secure-development baseline: pinned dependencies, SBOM, license inventory, source/build provenance, secret scanning, vulnerability review, signed release manifests, least privilege, backup/restore, and rollback evidence. Hashes/Merkle proofs demonstrate integrity, not truth or authority of observations. A signature binds signer identity and artifact integrity, not engineering correctness.

## 5. Design and drawing package workflow

TSM may prepare draft engineering design packages and structured CAD/GIS/BIM/3D sources. A document becomes an official sealed plan only after the responsible licensed professional reviews and accepts responsibility, signs/seals as required, and the owner/authority accepts it.

### 5.1 Design basis memorandum

Every project begins with a controlled memorandum containing project/site/owner/jurisdiction/scope; existing conditions and authoritative source inventory; survey control, horizontal/vertical datum, epoch, units and benchmarks; applicable laws, permits, adopted codes and standard editions; design life/load cases/hydrology/hydraulics/geotechnical criteria; environmental/utility/access/construction/operations constraints; alternatives and selection criteria; assumptions, exclusions, uncertainty, risks, and required discipline reviewers and signatories.

### 5.2 Drawing and schematic register

Select sheet families by project scope:
- G — cover, index, legends, notes, vicinity, design basis.
- V — survey control, benchmarks, existing topography, utilities and survey notes.
- C — demolition, layout, grading, drainage, erosion/sediment control and details.
- H — watershed, hydrology, HGL/WSE, floodplain, profiles, sections, structures.
- S — structural arrangement, framing, foundations, reinforcement and details.
- U — utility plans, profiles, conflicts and owner verification.
- E — electrical, instrumentation, power, single-line and controls where applicable.
- L — landscape, restoration and environmental controls.
- D — digital-twin asset IDs, model extents, LOD and source/semantic schedules.

Every sheet identifies project/sheet IDs, revision, issue purpose, scale/NTS, units, coordinate basis, vertical datum when elevations appear, source date, drafter/checker/reviewer roles, and seal area when required. Never copy a PE seal/signature onto drafts. Mark preliminary sheets NOT FOR CONSTRUCTION and identify unresolved hold points.

Plans, profiles, sections, details, schedules, and model views must reconcile to one design revision. Dimensions/elevations trace to survey control or explicit calculations. Existing/proposed conditions are distinct. Unverified utilities and subsurface assumptions are called out. Illustrative geometry is not dimensioned as surveyed.

### 5.3 Calculation package

Each calculation package contains design criteria and governing editions; input register with source/hash/time/units/datum/accuracy; equations or solver method with assumptions/boundaries; reproducible command/tool version/configuration; independent benchmark/check; sensitivity/uncertainty; outputs with units/significant figures; warning disposition; review comments/resolution; and responsible PE authorization where required.

## 6. Controlled workflow and approvals

1. Intake: scope, jurisdiction, owner, purpose, decision, record class.
2. Authority mapping: laws, permits, adopted criteria, editions, reviewers.
3. Source acquisition: official source, license, metadata, checksums, custody.
4. Geodetic lock: CRS, realization, epoch, vertical datum, units, grids, control.
5. Quality review: completeness, accuracy, consistency, lineage, uncertainty.
6. Model/design preparation: deterministic workflow and versioned inputs.
7. Independent technical verification: equations, benchmarks, tests, stability, calibration/validation.
8. Discipline review: civil, hydraulic, structural, geotechnical, survey, utility, environmental as applicable.
9. Professional authorization: required PE/PLS/authority review and signature.
10. Issue control: revision, purpose, distribution, record copy, supersession, checksum.
11. Monitoring/change control: source updates, design changes, incidents, drift, re-review.

No gate may be skipped by changing a UI status or JSON field without evidence and authorized review.

## 7. Certification-support matrix

This is an evidence checklist, not certificates TSM can issue.

| Work product | Evidence to assemble | Human/authority decision |
|---|---|---|
| Boundary/topographic survey | Field notes, control, adjustment, accuracy, datum/epoch, plats, metadata | Licensed surveyor and receiving authority |
| Elevation/terrain | LBS edition, LAS metadata, checkpoints, classification, NVA/VVA, lineage | Data owner/contracting authority; PE/PLS where required |
| Floodplain/hydraulic study | Hydrology, geometry, structures, calibration/validation, sensitivity, datum, native model | Responsible PE, floodplain administrator, FEMA/state/permit authority |
| Bridge/culvert/scour | Inspection, survey, geotechnical/bed data, HDS/HEC calculations, risk/countermeasures | Responsible PE and asset owner/DOT |
| Drainage/stormwater | Watershed, rainfall criteria, runoff model, routing, HGL, detention, outfall, permits | Responsible PE and local/state authority |
| Structural/foundation | Loads, geotechnical report, calculations, code editions, details, QA | Responsible structural/geotechnical PE |
| Utility/asset records | Owner records, field verification, uncertainty, access controls | Utility owner and applicable licensed designer |
| Environmental/wetlands | Delineation, resource surveys, alternatives, permit conditions | Qualified specialists and permitting agencies |
| Digital twin/3D tiles | Source manifest, CRS, semantics, geometry tests, hashes, rendering/performance | Data owner and engineering reviewer for intended use |
| Software/release | SBOM, signed build provenance, security tests, reproducibility, offline proof, rollback | System owner/security approver; not civil design certification |

For Indiana work, the official IPLA Engineering page identifies Indiana Code Title 25 Article 31 and Indiana Administrative Code Title 864 Article 1.1 as the governing statute/rules. Relevant provisions include IC 25-31-1-16 (seal and responsibility), IC 25-31-1-19 (public projects), and 864 IAC 1.1-7-3/-7-4 (application/signature and acceptance of responsibility). Confirm current official text and applicability to each work scope with the responsible PE, owner, authority, and counsel before issue. Do not infer whether a specific work product requires sealing without reviewing its scope and governing law. For Indiana public records, apply the responsible office's current IARA office-specific or County/Local General retention schedule; do not invent a universal retention period.

## 8. Verification and acceptance

Geodetic: test known control and published benchmarks; assert CRS/axis/units/epoch/datum/grid compatibility; verify operation, area of use, grid version/local error; negative-test unknown datum, unsupported area, missing grid, double conversion, and unit mismatch.

Terrain/3D: validate LAS headers/CRS/classification/density/metadata; DEM/DSM datum/nodata/seams/interpolation/checkpoints; CityGML semantics, GLB references, 3D Tiles structure/bounds/content hashes; benchmark on identified hardware and report actual frame-time/VRAM.

Hydraulic/civil: reproduce analytical/laboratory benchmarks; mass-balance/stability/timestep/mesh/sensitivity checks; compare independent observed events; report errors/uncertainty separately for elevation, depth, velocity, discharge, volume.

Provenance/release: verify hashes/signatures/chain/authorization; clean pinned build; backup restore/rollback; network-disabled offline run; independently compare publication hashes to release manifest.

## 9. Knowledge-base maintenance

Canonical locations:
- docs/ENGINEERING-KNOWLEDGE-BASE.md — framework and workflow.
- docs/ENGINEERING-WORKFLOWS-AND-DESIGN-DELIVERABLES.md — package and drawing controls.
- docs/ENGINEERING-EQUATION-CATALOG.md — sourced equations, hydraulic metrics, uncertainty propagation, and applicability cautions.
- docs/ENGINEERING-ASSISTANT-OPERATING-CHARTER.md — AI-assisted engineering research, implementation, verification, and professional-review boundaries.
- data/engineering/knowledge/authority-register-v1.json — machine-readable authority register.
- data/schemas/engineering-knowledge-record-v1.schema.json — knowledge record contract.
- data/engineering/knowledge/records/TSM-ENG-GOV-001-v1.json — initial governed engineering policy record, in DRAFT pending human technical review.
- database/migrations/100_engineering_knowledge_registry.sql — isolated append-only PostgreSQL knowledge/source/review registry.
- scripts/engineering/import_authority_register.py — deterministic, idempotent importer for authority sources and linked knowledge records; requires TSM_POSTGRES_DSN.
- backend/tests/test_engineering_knowledge_database_contract.py — static database/importer safety contracts.
- Existing canonical contracts in data/engineering, data/schemas, contracts/engineering, and existing engineering gate documents.

When a standard changes, create a new versioned record, record official publication/effective date and check date, identify affected code/data/workflows/reports, add migration/test/reviewer, retain superseded versions, and do not claim compliance until implementation and review evidence are complete.

Graphify repository indexing is currently unavailable for TSM under the connected workspace plan limit. A durable governance note was submitted to Graphify memory but is pending authorized review, not yet published team memory. This Git-tracked knowledge base is the project-controlled copy.

Release restriction: this framework supports technical assistance and evidence preparation. It does not authorize design, construction, survey certification, flood map amendment, permit issuance, regulatory acceptance, or professional sealing.


## 11. Sources examined for the initial register

- USGS Lidar Base Specification 2025 rev. A: https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-online
- USGS LBS data processing and handling: https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-data-processing-and-handling-requirements
- USGS topographic quality levels: https://www.usgs.gov/3d-elevation-program/topographic-data-quality-levels-qls
- NOAA NGS GEOID18 and technical details: https://www.ngs.noaa.gov/GEOID/GEOID18/ and https://www.ngs.noaa.gov/GEOID/GEOID18/geoid18_tech_details.shtml
- NOAA NGS NCAT and HTDP: https://www.ngs.noaa.gov/NCAT/ and https://www.ngs.noaa.gov/TOOLS/Htdp/
- FEMA National Flood Hazard Layer: https://www.fema.gov/flood-maps/national-flood-hazard-layer
- USACE HEC-RAS verification/validation references: https://www.hec.usace.army.mil/confluence/rasdocs/hgt/latest/reference-documents
- FHWA culvert and bridge-scour references: https://www.fhwa.dot.gov/engineering/hydraulics/culverthyd/culvert.cfm and https://www.fhwa.dot.gov/engineering/hydraulics/scourtech/scour.cfm
- OGC 3D Tiles 1.1, CityGML 3.0, and OGC API—Features: https://www.ogc.org/standards/3DTiles/ , https://www.ogc.org/standards/citygml/ , https://www.ogc.org/standards/ogcapi-features/
- NIST SSDF SP 800-218: https://nvlpubs.nist.gov/nistpubs/specialpublications/nist.sp.800-218.pdf
- Indiana IARA County/Local Retention Schedules: https://www.in.gov/iara/divisions/records-management/countylocal-records-management/countylocal-retention-schedules/

## 12. Peer-reviewed research reviewed at abstract level

The initial research register includes peer-reviewed work relevant to TSM. These references are contextual evidence, not adopted design standards or countywide validation:

- Alipour, Jafarzadegan and Moradkhani (2022), global sensitivity analysis for HEC-RAS 2D. Their case study identifies terrain/mesh resolution, roughness and boundary conditions as influential, with importance depending on output and perturbation scale. Use this to motivate TSM sensitivity analysis, not to hard-code universal parameter rankings. DOI: https://doi.org/10.1016/j.envsoft.2022.105398
- Liu, Shavers, Arundel and Qin (2026), evaluation of USGS 3DEP LiDAR for building heights. The study compares LiDAR-derived heights and other products across two urban sites; its metrics are not a Posey County validation or an acceptance threshold. DOI: https://doi.org/10.14358/PERS.25-00156R4
- Park and Guldmann (2019), LiDAR point classification for 3D city models. The work demonstrates the importance of separating roof, wall, ground and high-outlier returns before height estimation; its Columbus results are not automatically transferable to other acquisition conditions. DOI: https://doi.org/10.1016/j.compenvurbsys.2019.01.004

The initial register reviewed publisher/USGS abstracts or summaries, not full texts. Full-text methods, study data, and limitations must be reviewed before implementation decisions rely on these papers.
