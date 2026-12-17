# Indiana DNR INFIP 2.0 & eFARA Workflow Reference

Source: Indiana DNR Division of Water, *INFIP 2.0 Presentation & Quick Guide* (`portal.pdf`, Sept 2022; Doug Wagner, CFM & Alysson Oliger) — [INAFSM 2022 Portal PDF](https://www.inafsm.org/assets/Conference/2022/portal.pdf).

> **Epistemic & Regulatory Notice:** Indiana DNR Best Available Floodplain Layer (`BAFL`, `source_dnr=IDNR_MR` / `IDNR_ZONEA`) does **not** meet full requirements for a detailed FEMA study and does **not** relieve mandatory flood insurance coverage. For flood insurance determinations, **only** the currently effective **FEMA FIRM / NFHL** applies.

## Best Available Floodplain Layer (BAFL) Metrics

- **Completed:** 2018 (updated regularly and on demand)
- **Stream Coverage:** Nearly **19,000 stream miles** mapped/modeled
- **Flood Elevation Points (FEPs):** **2,550,000** points spaced at **50-foot intervals** along stream centerlines and overbanks (or lake boundaries)
- **Vertical Datum:** `NAVD88`
- **Horizontal CRS (REST Service):** `NAD83 / UTM Zone 16N` (`EPSG:26916`, meters)
- **Live FeatureServer:** `https://gisdata.in.gov/server/rest/services/Hosted/FloodHazard_BestAvai_DNR_Water_PROD/FeatureServer/0`

## BAFL vs. Effective FEMA FIRM

| Purpose | Authoritative Source | Notes |
| --- | --- | --- |
| Mandatory flood insurance & NFIP determinations | Effective FEMA FIRM (`NFHL`) | BAFL cannot be used to waive or determine mandatory insurance. |
| Zone A, unmapped flood-prone areas, or drainage > 1 sq mi | FARA / `eFARA` (`INFIP 2.0`) | Provides DNR floodplain analysis context and `NAVD88` FEPs. |
| Local ordinance mandate history | `IC 14-28-1-40` (historical) / `SEA 242` | `portal.pdf` (Sept 2022) cites `IC 14-28-1-40` (July 1, 2022); later repealed by Indiana **SEA 242**. |

## Official INFIP 2.0 `eFARA` Workflow

Portal: `https://infip.dnr.IN.gov` ([ArcGIS Experience](https://experience.arcgis.com/experience/8bf315c8212f44c387f528be429327c5))

1. **Zoom in** on the site until Flood Elevation Points (`FEPs`) appear.
2. **Open** the **FARA Report Generator** widget.
3. **Place** a Point of Interest (`POI`) at the parcel or structure.
4. **Select `MapScale`:** `6000`, `12000`, or `24000`, then click **Run** (`CreateINFIPReport` geoprocessing job outputs `INFIPReportPDF`).
5. **Reset before a new site:** Delete the previous point using the red trash can icon before placing a new POI.

### Five Scenarios Requiring Additional DNR Staff Review

1. Base Flood Elevation (`BFE`) on page 1 is unavailable.
2. The nearest FEP belongs to a different stream.
3. There is no delineated floodway.
4. The stream has no mapped floodplain.
5. The site lies in the mapped floodplain of a different stream without its own floodway.

## Permitting, Freeboard & Agency Contacts

- **Indiana DNR Division of Water (General / Better Data):** `water_inquiry@dnr.IN.gov` · `1-877-928-3755` (option 1) · `317-232-4160`
- **INFIP Inquiries:** `infipinquiry@dnr.IN.gov`
- **Flood Control Act (`IC 14-28-1`):** Permit required for construction, fill, or excavation in a floodway — [Permit Info](https://www.in.gov/dnr/water/2455.htm) · [e-Application](https://www.in.gov/dnr/water/4998.htm) (`$15.00` Enhanced Access Fee noted in 2020 sample FARA).
- **Local Freeboard:** Local ordinances may require lowest floor (including basement) at least **2 ft above BFE**.
- **Community Better-Data Submissions:** Send *Surveyed Cross-Sections*, *Bridges/Culverts*, or *Other* verified engineering data to `water_inquiry@dnr.IN.gov`.
- **FEMA LOMA-OAS (Out-As-Shown):** No elevation data needed if clearly outside the SFHA on the effective FIRM — [MT-EZ Form Instructions](http://www.fema.gov/mt-ez-form-instructions) · `1-877-336-2627`.
- **USACE Louisville District Regulatory Branch (Section 404 CWA / Section 10 RHA):** PO Box 59, Louisville, KY 40201-0059 · `(502) 315-6686`.
