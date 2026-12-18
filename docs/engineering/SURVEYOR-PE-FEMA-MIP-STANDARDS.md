# Surveyor (PLS), PE & FEMA MIP Engineering Standards Suite

Module: `backend/engineering/floodplain_pe_suite.py` · Tests: `tests/backend/test_floodplain_pe_suite.py`

> **Licensing & Authority Notice:** Every calculation emits `epistemic_class: "DERIVED_ENGINEERING_SCREENING"` and `seal_status: "REQUIRES_LICENSED_PLS_OR_PE_REVIEW"` with a deterministic SHA-256 `payload_sha256`. TSM does **not** replace a licensed Indiana Professional Surveyor (`IC 25-21.5` / `865 IAC 1-12`), Professional Engineer (`864 IAC 1.1`), or FEMA MIP determination. Verify active Indiana licenses at [Indiana PLA License Lookup](https://www.in.gov/pla/license/).

## Implemented Standards & API Endpoints

| Endpoint | Standard / Equation | Key Guardrails |
| --- | --- | --- |
| `GET /api/v1/engineering/standards` | FEMA, Indiana PLS/PE, NRCS TR-55, geodetic registry | `EPSG:2966` / `EPSG:26916`, `NAVD88`, `GEOID18` |
| `POST /api/v1/engineering/elevation-certificate` | FEMA EC geometry + **44 CFR 60.3(c)(5) / FEMA TB-1** | Fail-closed `NAVD88`; ≥2 openings, ≥1 sq in/sq ft enclosed area, bottom ≤1.0 ft above higher adjacent grade; basement counts as lowest floor |
| `POST /api/v1/engineering/mannings-channel` | $Q = \frac{1.4859}{n} A R^{2/3} S^{1/2}$ + bisection normal-depth solver | Trapezoidal/rectangular geometry, Froude number & flow regime (`SUBCRITICAL`/`CRITICAL`/`SUPERCRITICAL`) |
| `POST /api/v1/engineering/rational-peak` | Rational Method: $Q = C \cdot i \cdot A$ (cfs) | Fail-closed $0 < C \le 1$, $i > 0$, $A > 0$ |
| `POST /api/v1/engineering/scs-cn-runoff` | **NRCS TR-55** Curve Number ($S = 1000/CN - 10$, $I_a = 0.2S$) | Runoff depth (in) and optional volume (acre-ft); $30 \le CN \le 100$ |
| `POST /api/v1/engineering/rr2-readiness` | **NFIP Risk Rating 2.0** readiness checklist | Never fabricates FEMA proprietary actuarial dollar quotes |

## Existing Companion Modules in `backend/engineering/`
- `no_rise.py` — 44 CFR 65.10 / floodway no-rise checks
- `bishop.py` — Bishop slope stability screening
- `hec_hms_ras_workflow.py` / `hecras_hdf5.py` / `hecras_geometry.py` — HEC-HMS & HEC-RAS integration
- `stage_calibration_gate.py` — Stage calibration verification gate
