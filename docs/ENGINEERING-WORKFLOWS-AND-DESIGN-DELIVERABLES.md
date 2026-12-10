# TSM Engineering Workflows and Design Deliverable Controls

Status: Controlled draft. Project-specific criteria and responsible authority must be established before design use.

## 1. Intake and discipline routing

Record work-package ID, owner, site/asset IDs, jurisdiction, intended decision, deliverable type, schedule, confidentiality classification, and requested engineering authority. Route to geodesy/survey, civil/site, hydrology/hydraulics, structural/bridge, geotechnical, transportation, drainage, utility, electrical/controls, environmental, software/security, or records management as applicable.

A generic "senior engineer" role does not replace jurisdiction-specific licensure or discipline competence. One project may require several independently responsible professionals.

## 2. Standard work-package record

Use existing TSM repository conventions and canonical storage; do not create duplicate systems. A logical package may contain:
- 00_intake
- 01_authority_and_design_basis
- 02_source_register
- 03_survey_and_geodesy
- 04_existing_conditions
- 05_calculations
- 06_models
- 07_drawings
- 08_specifications
- 09_quantities_and_estimates
- 10_qa_qc
- 11_reviews_and_approvals
- 12_issued_records
- 13_change_and_operations

## 3. Design basis and alternatives

Create a design basis memorandum before calculations. Identify governing authority/adopted edition; coordinate frame/realization/epoch/vertical datum/units/benchmarks; existing-condition sources and accuracy; design criteria/load cases/hydrology/hydraulic boundaries/geotechnical assumptions/environmental constraints; alternatives; uncertainty; exclusions; and owner/agency decisions.

Unresolved information is an explicit hold point. No default is inserted merely to make a model run. A documented standard parameter may be used only when appropriate to the modeled case and visibly identified/reviewed.

## 4. Engineering drawing set

Select sheets by scope:
- G: cover, index, legends, notes, vicinity, general criteria.
- V: survey control, benchmarks, existing topography, utility quality and survey limitations.
- C: civil layout, grading, drainage, erosion/sediment control, construction details.
- H: watershed maps, hydrology, hydraulic profiles/sections, water surface and floodplain analysis.
- S: structural general arrangement, framing, foundations, reinforcement and details.
- U: utility plans, profiles, conflicts and details.
- E: electrical single-line, instrumentation, power and controls where applicable.
- L: landscape, restoration and environmental controls.
- D: digital-twin asset index, model extents, LOD and source/semantic schedules.

Every sheet carries project/sheet IDs, revision, issue purpose, scale/NTS, units, coordinate basis, vertical datum when elevations appear, source date, drafter/checker/reviewer roles, and PE/PLS seal area when required. Never place a copied seal/signature on a draft. Mark preliminary drawings NOT FOR CONSTRUCTION and list unresolved hold points.

Plans, profiles, sections, details, schedules and model views reconcile to the same revision. Dimensions/elevations trace to source control or explicit calculations. Existing/proposed conditions are distinct. Unverified utility locations and subsurface assumptions are called out. Illustrative geometry is not dimensioned as surveyed.

## 5. Calculation and model records

Every package includes design criteria/editions; source input inventory with IDs, hashes, timestamps, units, datum, uncertainty and evidence class; equations or solver methods and boundary conditions; reproducible command/tool version/configuration; benchmark and independent check; sensitivity/uncertainty; results with units/significant figures; warning disposition; reviewer comments and change history; and human authorization for issue purpose.

A model is not accepted because it converges. A map is not accepted because it renders. A tile is not accepted because it validates structurally. Each needs evidence appropriate to its intended use.

## 6. Change control and release

Changes to source data, CRS/grid, datum realization, model geometry, roughness, solver version, boundary conditions, code edition, design criteria, or asset identity trigger impact review. Recompute affected outputs, preserve issued records, and record supersession. Never mutate an issued artifact in place.

Release bundles include manifest, checksums, source register, native project files, calculations, drawings, review dispositions, software SBOM, tests, and rollback/recovery evidence. Apply IARA-approved retention schedules to records created by Indiana public offices; period depends on record series and office.

## 7. Engineering sign-off

The responsible licensed professional defines and accepts responsibility for engineering work they seal. Reviewers work within competence. TSM can prepare and check evidence, but cannot issue a PE seal, survey certification, permit, flood map amendment, or approval-for-construction by itself.
