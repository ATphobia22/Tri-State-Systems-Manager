# TSM release baseline and rollback evidence — 2026-11-29

## Scope

This record captures the last known-good production deployment and its retained CI artifacts. It is a reproducibility and rollback pointer, **not** an engineering certification, full offline-air-gap proof, or proof that every published byte was independently downloaded.

- Repository: `ATphobia22/Tri-State-Systems-Manager`
- Main commit: `03775a970a96b2ec1594a5f259ac2d47150cf98d`
- Production build/deploy run: [#46133901221](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901221)
- Offline Linux runtime run: [#46133901223](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901223)
- Offline Windows x64 runtime run: [#46133901347](https://github.com/ATphobia22/Tri-State-Systems-Manager/actions/runs/46133901347)

All three runs completed successfully on 2026-11-28 for the same main commit.

## Retained artifacts and SHA-256

The hashes below are the GitHub Actions artifact archive digests returned by the GitHub API. They identify the ZIP artifact archives, not the contents of each file within those archives.

| Artifact | Run | Artifact ID | Size (bytes) | SHA-256 |
|---|---:|---:|---:|---|
| Windows x64 offline runtime | 46133901347 | 15259800378 | 995,826,530 | `42b86268492a6c5c067cdb22c1bc52e59bb79110de4375fcfaf2e8e45bc3e6f0` |
| Linux offline runtime | 46133901223 | 15259111362 | 630,876,532 | `4f3aa60e4d2c6680fbbd5271a4bed0f201a7809354cd83afd9a161638aca2cec` |
| Cesium render bundle | 46133901221 | 15259805170 | 3,226,670 | `7721c22ac07ec7797f5f9e214b61168397db4323c29cd0f718803f2509d96431` |
| Cesium release receipt | 46133901221 | 15259356254 | 541,110 | `a3575c229e8e9e21a0b7b768acc00e8ccc24e668be62853e0240a4db448bf0bb` |
| Posey building 3D Tiles artifact | 46133901221 | 15259325974 | 2,013,317 | `6f909dc9422fe36561a219e8d3ff37704ce46fb61ef61dd48b0f71ac90ab65f1` |
| Published verification receipt ZIP | 46133901221 | 15259043089 | 1,015 | `79b2a5e8250ff12674177e70d5b54288fb04bdd55d3ba4e08c1596dc17974bef` |

## Publication verification limits

The downloaded verification receipt ZIP was independently hashed and matched the GitHub artifact digest above. Its JSON reports:

- `gitSha`: `03775a970a96b2ec1594a5f259ac2d47150cf98d`
- `manifestedFileCount`: 14,040
- `sampledFileCount`: 8
- `status`: `REMOTE_SAMPLES_MATCH_BUILD`
- `samplingLimitation`: `NOT_ALL_PUBLISHED_FILES_DOWNLOADED`
- `surveyAccuracyVerified`: `false`
- `regulatoryAcceptance`: `false`

The receipt's eight sampled remote file hashes match the build receipt. This is sample verification only; it is not full byte-for-byte verification of all 14,040 published files. The public Pages host could not be independently fetched by the external browser check during this review.

The downloaded release receipt also reports `classification=RELEASE_BYTE_INTEGRITY_ONLY`, `publicationVerification=NOT_PERFORMED_BY_BUILD`, and `totalAssetBytes=335,070,109`. Its 3D Tiles inventory contains 718 GLB content files, 539 subtree JSON files, and 539 binary subtree buffers. These are build-manifest counts, not proof that all remote objects were fetched or that all 12,450 building identities have accepted mesh coverage.

## Live geospatial and observation acquisition evidence

Two additional scheduled evidence runs completed on main SHA `03775a970a96b2ec1594a5f259ac2d47150cf98d`:

| Evidence | Run | Artifact ID | Size (bytes) | SHA-256 |
|---|---:|---:|---:|---|
| Government live-source metadata snapshots | 46272441130 | 15314119781 | 16,955 | `dfae634230307dffcc84d3dd2ee12a8f242fa66d42e1f4762b373da085efec7f` |
| Ohio–Wabash USGS gage observations | 46237869960 | 15300965429 | 7,185 | `579fe0f1b372811b8be188ab800978782bd96af58d669c70fcc1afefa0d56123` |
| Community COP observation layer | 46237869960 | 15300384620 | 1,270 | `fb94251e5bb6b15a2ecd064048228e2dc2afa57d17317db759a7f73678b9970f` |

The government metadata artifact contains three source metadata manifests (FEMA NFHL, NOAA weather-point metadata, and USGS 3DEP metadata), each marked `validationStatus=UNVERIFIED`. This is source discovery evidence, not accepted terrain, NFHL parcel, or weather forcing ingestion.

The USGS observation artifact contains 66 samples across stations 03322000, 03377500, and 03378500. The inspected 03378500 records are parameter code `00065`, unit `ft`, approval `Provisional`: raw station gage height, **not NAVD88 water-surface elevation**. The projection receipt reports 66 events verified; that does not establish a gage-zero conversion or calibrated hydraulic boundary.

## Native installer artifacts from persistence PR #762

The separate PR #762 build for head `c1658b219a38954d3939d95fd960a39c33c33a1d` passed Windows, Linux, macOS and integrity jobs. These are candidate PR artifacts, not a main release:

| Artifact | Artifact ID | Size (bytes) | SHA-256 |
|---|---:|---:|---|
| Windows MSI/NSIS | 15321385875 | 172,081,984 | `60ae874e737e573022b7fbe4f0f132a73bcee029351b3c1d7c1b7723b1077310` |
| macOS DMG | 15320687010 | 86,752,993 | `5016f474c7f2753bec8864e7d8bb09243dd851ef625eb991d2762a5bc4e992b6` |
| Linux installers | 15320457255 | 251,764,300 | `c0063746b2f382d966e001b5461706e2c7b3a16f5d893c2d740b3f8cd57fc8f9` |
| Cross-platform integrity receipt | 15320628672 | 509 | `2cb6e12c894ce0fe7666d304132515de48d592b281bcfbe47227bc9564958378` |

## Artifact retention

The main Windows offline runtime artifact is retained until 2026-12-28. The main Linux offline runtime and production deployment artifacts are retained until 2027-02-26. The PR #762 installers are retained until 2027-02-27. Download and independently archive the required release artifacts before these expiry dates; GitHub Actions artifact retention is not a durable backup strategy.

## Rollback procedure

1. Preserve this record and download the artifacts above, verifying the ZIP digests before extraction.
2. Restore source to the exact last-known-good main commit:
   `03775a970a96b2ec1594a5f259ac2d47150cf98d`.
3. Rebuild and publish using the repository's protected production Pages workflow from that commit; do not reuse a newer unverified artifact.
4. Verify the deployed site against the saved release receipt and retain the new deployment run ID and artifact hashes.
5. If the Pages deployment platform does not provide a safe rollback, redeploy the last-known-good build from the pinned commit and verify publication before declaring recovery.

**Rollback has not been executed in this record.** The artifact pointers and source commit are retained as rollback inputs; a tested rollback still requires an authorized deployment and post-deployment verification.

## Outstanding release gates

This baseline must not be mistaken for completion of the expanded 4D engineering twin. At the time of recording:

- The building tile artifact is a build artifact; it does not close the current 23,082-building height coverage gap.
- The published verification receipt explicitly reports no survey accuracy verification and no regulatory acceptance.
- Hydraulic solver generation/calibration, datum-specific validation, complete regional coverage, full publication download verification, and independent human engineering review remain separate gates.
- The desktop PR #762 installers are not yet a reviewed/merged release.
