# TSM Engineering Equation and Model-Metric Catalog

**Status:** Research reference / draft. Equations are not project design criteria and have no default acceptance tolerances. Each application must identify governing standards, units, assumptions, source data, and independent review.

## 1. Geodetic heights

### Ellipsoid to orthometric height

For a compatible geodetic frame, geoid model, and vertical datum:

\[
H = h - N
\]

- H: orthometric height in the target vertical datum.
- h: ellipsoid height in the compatible reference frame/realization and epoch.
- N: geoid height from the matching geoid model.

For GEOID18, NGS specifies NAD83(2011) epoch 2010.00 ellipsoid heights and NAVD88 orthometric heights in CONUS. This equation is not permission to combine arbitrary WGS84, ITRF, NAD83 realization, local datum, tidal datum, or water-surface heights. NCAT does not currently perform ellipsoid-to-orthometric conversion. Use the supported NGS geoid workflow and preserve its exact model/grid/version and uncertainty.

### Uncertainty propagation

For H = h - N:

\[
\sigma_H^2 = \sigma_h^2 + \sigma_N^2 - 2\operatorname{Cov}(h,N)
\]

If independence is justified, the covariance term may be zero. Do not assume independence without evidence. GEOID18's estimated uncertainty excludes errors inherent in NAVD88 and its underlying gravimetric model; include the ellipsoid-height uncertainty and control quality. The 1.27 cm nationwide standard deviation reported for GEOID18's fit to used CONUS benchmarks is not a blanket total-height accuracy specification.

## 2. Flood depth and water-surface comparisons

For compatible water-surface elevation and terrain elevation:

\[
d(x,y,t) = \max\left(0,\; WSE(x,y,t)-z_{ground}(x,y,t)\right)
\]

Both surfaces must share compatible horizontal positioning, vertical datum, units, epoch/time basis, and spatial support. Keep negative raw differences for diagnostics; the clipped depth is a display/physical-depth convention, not a substitute for QA. Preserve nodata, wet/dry thresholds, terrain uncertainty, and model uncertainty separately.

For a change between two scenarios:

\[
\Delta WSE = WSE_{scenario\;B}-WSE_{scenario\;A}
\]

A positive value means scenario B has a higher modeled water surface at that location under the stated model configuration. It is not automatically a regulatory floodway/no-rise conclusion.

## 3. Open-channel hydraulics

### Continuity

\[
Q = A V
\]

- Q: discharge.
- A: flow area normal to the flow direction.
- V: section-mean velocity.

Units must be consistent. For unsteady flow, preserve storage/change-in-storage and lateral inflow/outflow terms; do not apply a steady section identity as a complete reach mass balance.

### Manning uniform-flow relation

\[
Q = \frac{1}{n} A R^{2/3} S_f^{1/2}
\]

- n: Manning roughness coefficient with units/convention appropriate to the selected unit system.
- R: hydraulic radius, flow area divided by wetted perimeter.
- S_f: friction/energy slope.
- A: flow area.

This is a uniform-flow relation and should not be treated as a universal replacement for the governing HEC-RAS equations. Roughness is a calibrated/model parameter, not a visual texture attribute. Document channel/floodplain segmentation, vegetation, obstructions, season, calibration basis, and sensitivity.

### One-dimensional energy equation

\[
z_1+y_1+\alpha_1\frac{V_1^2}{2g}
=
z_2+y_2+\alpha_2\frac{V_2^2}{2g}+h_L
\]

This form is a steady 1D energy balance between sections, with velocity-distribution coefficients and total head loss. Its application requires a defined datum, section locations, energy-loss treatment, and appropriate flow regime. Hydraulic jumps, rapidly varied flow, pressure flow, structures, lateral exchange, and unsteady flow require suitable specialized treatment.

## 4. Model comparison and validation metrics

For observed values O_i and simulated values S_i:

### Bias

\[
Bias = \frac{1}{n}\sum_{i=1}^{n}(S_i-O_i)
\]

### Mean absolute error

\[
MAE = \frac{1}{n}\sum_{i=1}^{n}|S_i-O_i|
\]

### Root mean square error

\[
RMSE = \sqrt{\frac{1}{n}\sum_{i=1}^{n}(S_i-O_i)^2}
\]

### Nash-Sutcliffe efficiency

\[
NSE = 1-\frac{\sum_{i=1}^{n}(S_i-O_i)^2}
{\sum_{i=1}^{n}(O_i-\bar{O})^2}
\]

Report the metric, sample count, spatial/time distribution, observed-data uncertainty, event, units, and independent/ calibration status. NSE is undefined when the observed denominator is zero. These metrics do not define universal pass/fail thresholds and can conceal spatially concentrated errors. Evaluate water levels, timing, extent, velocity, and discharge separately where the application requires them.

## 5. Terrain, cut/fill, and volume

For a defined design surface and existing surface over a common domain A:

\[
V_{net}=\int_A\left(z_{design}(x,y)-z_{existing}(x,y)\right)\,dA
\]

A raster approximation is:

\[
V_{net}\approx\sum_{i=1}^{m}(z_{design,i}-z_{existing,i})A_i
\]

State the sign convention (positive fill or positive cut), horizontal area method, projected CRS/units, vertical datum, cell size, nodata treatment, breaklines, surface interpolation, and uncertainty. For cut and fill totals, integrate positive and negative parts separately. Do not compare rasters in incompatible datums or treat a resampled raster as datum transformed.

## 6. Accuracy and uncertainty

For residuals e_i = estimate_i - reference_i, the generic sample RMSE is:

\[
RMSE = \sqrt{\frac{1}{n}\sum e_i^2}
\]

This is only the generic residual statistic. It does not replace the exact ASPRS/USGS NVA/VVA procedure, land-cover stratification, survey-error accounting, checkpoint independence, or reporting requirements applicable to the source contract.

For a derived quantity f(x) with input covariance matrix Σ_x, first-order propagation is:

\[
\Sigma_f \approx J\,\Sigma_x\,J^T
\]

where J is the Jacobian of f with respect to inputs. This linear approximation may be inadequate for nonlinear, thresholded, discontinuous, or strongly non-Gaussian systems; use Monte Carlo or other appropriate methods and document distributions/correlation where warranted.

## 7. 3D and data-quality interpretation

- H3 is a hierarchical spatial indexing system. An H3 index is not a CRS, survey control, vertical datum, or accuracy statement.
- 3D Tiles geometric error controls level-of-detail refinement. It is not a positional accuracy statistic or proof of building-height correctness.
- A model's mesh resolution is not equivalent to ground-sample resolution or survey accuracy.
- Visual realism, texture resolution, polygon count, and GPU frame time do not establish geodetic or engineering accuracy.

## 8. Required implementation record

Every implemented formula or metric must include:
- Named input fields, units, coordinate/datum requirements, and null behavior.
- Preconditions, flow regime or method applicability, and assumptions.
- Numeric stability and domain checks.
- Reference case with expected result and independent comparison.
- Error/uncertainty reporting and failure behavior.
- Software version, source revision, command, configuration, and artifact hash.
- Human review/authorization appropriate to the intended decision.

## Primary references

- NOAA NGS GEOID18 technical details: https://www.ngs.noaa.gov/GEOID/GEOID18/geoid18_tech_details.shtml
- NOAA NGS NCAT: https://www.ngs.noaa.gov/NCAT/
- USGS Lidar Base Specification 2025 rev. A: https://www.usgs.gov/ngp-standards-and-specifications/lidar-base-specification-online
- USACE HEC-RAS reference documents and verification/validation: https://www.hec.usace.army.mil/confluence/rasdocs/hgt/latest/reference-documents
- FHWA culvert hydraulics: https://www.fhwa.dot.gov/engineering/hydraulics/culverthyd/culvert.cfm
- FHWA bridge scour: https://www.fhwa.dot.gov/engineering/hydraulics/scourtech/scour.cfm

**Use restriction:** This catalog is an equation reference. It does not supply site-specific parameters, adopted criteria, design tolerances, calibrated models, or a professional engineering opinion.
