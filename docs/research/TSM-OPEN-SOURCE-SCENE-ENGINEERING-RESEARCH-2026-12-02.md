# TSM open-source scene, reconstruction and interoperability research

**Research date:** 2026-12-02  
**Scope:** Extend the existing Tri-State Systems Manager console and geospatial 4D/5D scene pipeline. Candidate discovery does not imply that a package, asset pack, exporter, or runtime adapter has been installed.

## Executive architecture decisions

1. Keep MapLibre GL JS as the geospatial source-layer viewport and migrate the 3D scene runtime to Babylon.js with NASA-AMMOS 3D Tiles Renderer and local PBR/GLB packaging. The existing Three.js adapter is migration debt, not the target for new 3D work.
2. Use Blender as the local scene-authoring hub and glTF 2.0/GLB as the browser delivery format. Retain source asset identity, license, attribution, source URL, content hash, transforms, units, material channels, and derivation history.
3. Separate measured engineering layers from artistic scene dressing. Crowds, traffic, foliage, grass, cinematic water, sky and props may enrich the scene but must never overwrite surveyed terrain, survey control, observed river stage, FEMA layers, or HEC-RAS/SWMM results.
4. Treat photogrammetry as an offline source-data pipeline. Camera reconstruction and dense models are not automatically engineering-grade elevations. Require GCP/checkpoint validation, explicit CRS, vertical datum, units, geoid model/epoch where applicable, residual report, and SHA-256 provenance.
5. Keep video, mesh and texture compression separate: AV1 is video; Draco/Meshopt are geometry; KTX2/Basis Universal are textures.
6. Treat Lumen and Unreal Path Tracer as native Unreal capabilities under Epic's engine license, not open-source browser libraries. Lumen is real-time GI/reflections; Path Tracer is an offline/high-quality render path.
7. Treat Datasmith as a versioned native Unreal interoperability option. Import, Direct Link, Auto Sync and viewport-camera synchronization differ by source application and exporter version; they are not universal one-click capabilities.
8. Keep the 5D manifest's existing dimensions intact: 3D spatial + UTC time + scenario. GPU resource budgeting is orthogonal to those dimensions, not a new spatial axis.

## Existing TSM foundation

The current repository already includes:
- MapLibre geospatial rendering and Babylon.js scene rendering; the Three.js 3D Tiles adapter is legacy migration debt.
- Cesium 3D Tiles 1.1 and the NASA-AMMOS 3D Tiles Renderer.
- Adaptive screen-space-error refinement, WebGL2 depth-query occlusion, and WebGPU capability probes.
- Local PBR/GLB packaging and Blender-oriented material baking.
- Scene lighting presets and visual-only weather overlays in the 4D Atlas.
- A 5D scene-manifest contract whose title defines 3D spatial + UTC time + scenario.

A confirmed telemetry defect was found in the existing VRAM monitor: it read performance.memory (JavaScript heap) and treated that as a physical VRAM proxy, although WebGPU does not expose total physical VRAM. The branch removes that false claim, estimates geometry and texture payloads from the active legacy Three.js scene and the Babylon preview scene, compares those estimates to an explicit 512 MiB TSM application budget (configurable per renderer), and keeps JS heap pressure diagnostic-only. The Babylon adapter also supplies a per-tile cache accounting plugin with a 128 MiB policy reserve when a tile's GPU payload cannot be inspected, and caps both cached bytes and resident tile count. These are application allocation estimates, not driver-reported VRAM readings; they exclude browser compositor allocations, render targets not reachable from the scene graph, driver overhead, other tabs and other GPU clients.

## Asset libraries and scene dressing

| Candidate | Published terms / role | TSM decision |
|---|---|---|
| [ambientCG](https://ambientcg.com/) | CC0 material, texture, HDRI and model assets | Preferred PBR source after per-asset license/source receipt and SHA-256 capture |
| [Poly Haven](https://polyhaven.com/) | CC0 HDRIs, textures and 3D models | Preferred environment/material source; mirror locally after provenance capture |
| [Kenney](https://kenney.nl/assets) | CC0 asset packs; predominantly stylized props, vehicles and characters | Suitable for stylized set dressing, not a photorealistic source |
| [Quaternius](https://quaternius.com/) | Modular buildings, vehicles, foliage and animated characters; verify pack-level terms | Evaluate pack-by-pack; never assume all packs share one license |
| [OpenGameArt](https://opengameart.org/) | Mixed per-asset licenses and attribution | Supplementary only; reject ambiguous licensing |
| [SUMO](https://github.com/eclipse-sumo/sumo) | EPL-2.0, with GPL-2.0-or-later as a secondary option; microscopic traffic and pedestrian simulation | Priority offline traffic/scenario engine; export trajectories for instanced browser vehicles |
| [Recast Navigation](https://github.com/recastnavigation/recastnavigation) | Zlib; navmesh/pathfinding and DetourCrowd agent steering | Priority for bounded pedestrian/vehicle navigation, not crowd animation or asset rendering |
| [CARLA](https://github.com/carla-simulator/carla) | MIT code, CC-BY assets, Unreal Engine license and optional third-party SDK notices | Optional native vehicle/sensor simulation lab; too heavyweight for browser runtime |
| [Open3D](https://github.com/isl-org/Open3D) | MIT; point-cloud registration, processing and 3D QA | Priority offline photogrammetry/LiDAR QA utility |
| [Blender](https://www.blender.org/) | GPL-licensed authoring application; exported asset licensing is separate | Local DCC hub for Geometry Nodes, procedural vegetation, crowds/vehicles staging, PBR baking and GLB/USD export |

Catalog categories to implement: buildings/facades/roofs, roads and street furniture, vehicles, pedestrians/crowds, trees, shrubs, grass, rocks, ground cover, water materials, sky/HDRI, decals, PBR surfaces and animation clips.

Runtime rules:
- Static props: instancing, spatial batching, LOD and shared materials.
- Vehicles and people: fixed-step deterministic simulation, bounded pools, route/network constraints and collision budgets.
- Vegetation: clustered instancing, distance-based density, wind animation and seasonal variants.
- Water: separate visual surface plus measured hydraulic fields; never invent WSE/depth/velocity.
- Materials: glTF PBR, KTX2/Basis Universal, material atlases and reproducible bake settings.
- Every asset: source URL, license/SPDX, attribution, source SHA-256, package SHA-256, version, format, dimensions, units, category, author, and DERIVED/AUTHORITATIVE classification.

## Photogrammetry and reconstruction

| Project | Main role | TSM recommendation |
|---|---|---|
| [OpenMVG](https://github.com/openMVG/openMVG) | Structure-from-Motion, camera intrinsics/extrinsics and sparse point cloud | Candidate camera-geometry stage; pin upstream revision and test camera models |
| [OpenMVS](https://github.com/cdcseacave/openMVS) | Multi-view stereo, dense cloud, mesh and texture reconstruction; AGPL-3.0 | Pair with a validated SfM stage; isolate the worker and review AGPL obligations; verify scale, GCP fit, topology and reprojection |
| [COLMAP](https://github.com/colmap/colmap) | SfM/MVS, sparse/dense reconstruction and repeatable CLI; BSD-3-Clause for COLMAP with third-party notices | Priority local reconstruction baseline |
| [AliceVision / Meshroom](https://alicevision.org/) | Node-based photogrammetry and artist-facing reconstruction graph; project uses MPL-2.0 | Evaluate for reproducible DCC workflow and cacheable graph outputs |
| [Nerfstudio](https://docs.nerf.studio/) | NeRF and neural scene reconstruction | Appearance-derived visualization only; not a surveyed DTM or certified surface |
| [MicMac](https://github.com/micmacIGN/micmac) | Metric photogrammetry and geospatial mapping workflows | Evaluate against GCP/checkpoint benchmarks and pinned build/license |
| [OpenDroneMap / ODM](https://github.com/OpenDroneMap/ODM) | Separate drone imagery pipeline to orthophoto, point cloud, DSM/DTM and textured model; AGPL-3.0 | Evaluate as an independent engine; do not assume it is the current WebODM processing backend |
| [ODX](https://github.com/WebODM/ODX) | WebODM ecosystem photogrammetry engine; AGPL-3.0; OpenSfM 1.0, GPU feature matching and checkpoint support | Priority current batch-engine candidate; supports georeferenced imagery/point-cloud/DEM/model outputs and optional 3D Tiles, COG and COPC; isolate worker and review copyleft |
| [WebODM](https://github.com/WebODM/WebODM) | Independent AGPL-3.0 web application (no longer affiliated with OpenDroneMap as of 2026); supports ODX, MicMac and LGT engines | Preferred user-facing authoring/workflow candidate; pin engine and container digests, GCP/checkpoint and provenance gates |
| [OpenSplat](https://github.com/WebODM/OpenSplat) | AGPL-3.0 CPU/GPU Gaussian Splatting; accepts ODX/OpenSfM/COLMAP/OpenMVG/Nerfstudio projects; exports PLY/SPLAT/SPZ/RAD | Optional appearance-only output; upstream estimates ~2 GB GPU per million Gaussians, so require tiled/LOD streaming and explicit VRAM-budget tests |

Required pipeline: rights-cleared overlapping imagery + camera metadata + surveyed GCP/checkpoints → ODX/OpenMVG/COLMAP/MicMac camera solution and sparse cloud → OpenMVS/ODX dense MVS/point cloud/mesh → orthophoto + DSM + DTM + textured mesh → horizontal CRS and vertical datum/unit/geoid validation → checkpoint residual report → source hash and transform receipt → derived 3D Tiles/GLB. OpenSplat is a separate optional branch from camera poses + sparse points to appearance-only PLY/SPLAT/SPZ/RAD; never substitute it for surveyed elevation or hydraulic evidence.

WebODM's current ecosystem has changed: it is no longer affiliated with OpenDroneMap and does not use ODM; the 2026 WebODM application supports ODX, MicMac and LGT processing engines. ODX is the separate AGPL-3.0 photogrammetry engine, while OpenSplat is an AGPL-3.0 CPU/GPU Gaussian-splat trainer in that ecosystem. Do not treat WebODM as an ODM user interface or collapse these separate projects into one dependency.

A NeRF or Gaussian splat may be visually convincing without being metrically valid. Preserve source imagery, camera solution, point cloud, raster products and independent checkpoints. Do not use appearance-only reconstruction for certified elevations or flood determinations.

## Rendering and advanced graphics

| Technology | License/status | Appropriate role |
|---|---|---|
| [Three.js](https://github.com/mrdoob/three.js) | MIT; already used | Current browser 3D runtime |
| [NASA-AMMOS 3D Tiles Renderer JS](https://github.com/NASA-AMMOS/3DTilesRendererJS) | Apache-2.0; already used | Keep one owner for tileset traversal, SSE refinement and tile lifecycle |
| [Babylon.js](https://github.com/BabylonJS/Babylon.js) | Apache-2.0 | Installed in the local console bundle and wired to a geometry-only 3D Tiles migration preview; structural metadata/state-word parity remains a production gate |
| [CesiumJS](https://github.com/CesiumGS/cesium) | Apache-2.0 | Existing geospatial globe/3D Tiles option |
| [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) | BSD-3-Clause | Existing 2D/terrain/custom-layer host |
| [OpenUSD](https://github.com/PixarAnimationStudios/OpenUSD) | Apache-2.0 | Native/DCC scene interchange; not a browser delivery replacement |

Babylon.js 3D Tiles support is an adapter path through the 3D Tiles renderer ecosystem. It does not justify adding a second independent traversal/culling pipeline to the current TSM map renderer.

### Lumen, Path Tracing, and Open-Source Alternatives

Epic's Lumen documentation describes dynamic global illumination and reflections integrated with Nanite, World Partition and Virtual Shadow Maps. Epic's Path Tracer is an offline/high-quality rendering path. These are useful in an optional native Unreal workflow, but Unreal is source-available under Epic's engine license, not an OSI open-source engine. Neither Lumen nor the Unreal Path Tracer is a drop-in browser API.

Open-source high-end rendering alternatives have different deployment roles:

- [Blender Cycles](https://github.com/blender/blender) — GPL-3.0-or-later physically based offline path tracer. Excellent reference-render and asset-validation pipeline; GPL obligations must be reviewed before distributing linked binaries or modifications.
- [Mitsuba 3](https://github.com/mitsuba-renderer/mitsuba3) — BSD-3-Clause research-grade physically based renderer with CPU/GPU variants. Strong for material, lighting and sensor/render validation; not a real-time browser renderer.
- [OSPRay](https://github.com/RenderKit/OSPRay) — Apache-2.0 scalable CPU ray-tracing and scientific visualization framework; useful for native engineering visualization, not a direct browser replacement.
- [Intel Embree](https://github.com/RenderKit/embree) — Apache-2.0 high-performance CPU ray-tracing kernels that can accelerate native renderers; it is not a standalone path tracer.

For TSM, keep Babylon.js as the interactive browser scene engine and treat Cycles/Mitsuba as optional offline reference-render pipelines. OSPRay/Embree are native acceleration/visualization candidates. Do not bundle any of these into the browser runtime without a separate performance, deployment and license review. Validate exact engine, exporter and target-GPU versions before promising performance.

### Water, foliage and crowds

- Water: use HEC-RAS/SWMM outputs for physical extent, depth and velocity. Render those fields with depth-aware absorption, flow vectors and shoreline blending. A separate shallow-water solver is a research/sandbox tool until calibrated and independently benchmarked.
- Grass/foliage: use Blender Geometry Nodes or procedural instancing for authoring; export clustered assets or instanced feature data. Keep land-cover/species source metadata separate from decorative scattering.
- Crowds/vehicles: fixed-step deterministic simulation, instancing, pooled animation, bounded collision/route calculations and regional LOD. Avoid one heavyweight skeletal actor per person in the regional view.
- Materials/textures: glTF PBR; KTX2/Basis Universal; shared material atlases; retain original maps and bake recipe.

## Neural rendering and WebGPU research update

Recent research points toward **hierarchical, streamed, memory-bounded scene representations**, not monolithic splat uploads:

- [WebSplatter: Enabling Cross-Device Efficient Gaussian Splatting in Web Browsers via WebGPU](https://arxiv.org/abs/2602.03207) (Han et al., 2026) proposes a wait-free hierarchical radix sort, opacity-aware geometry culling, and dynamic splat sizing. The paper reports 1.18×–4.5× speedups against its tested web-viewer baselines and reports memory-related failures in competing implementations on some mobile hardware. These results are hardware- and scene-specific; its paper lists an anonymized code artifact, not a stable, verified upstream package for TSM to adopt.
- [HiGS: A Hierarchical Architecture for Fast Differentiable 3D Gaussian Splatting](https://arxiv.org/abs/2611.31918) (NVIDIA, 2026-11-24) studies decoupling the spatial partitioning and rasterization workloads. It is relevant to TSM's future GPU scheduling, but is not yet a dependency or a benchmark result on TSM hardware.
- [Atlas: Algorithm-Hardware Co-Design for On-Device City-Scale 3D Gaussian Splatting in VR](https://arxiv.org/abs/2609.02352) (2026) describes hierarchical LoD trees, temporal-aware traversal, and moving Gaussian attributes between GPU memory, CPU memory and local storage. This is a research architecture; TSM should validate its principles with measured regional data before implementing a separate splat runtime.
- [MobileSplat: Real-Time Streaming and Rendering of City-Scale 3D Scenes for Mobile Platforms](https://consensus.app/papers/liang-liu-mobilesplat-realtime-streaming-and-rendering-of/w:2c309207-79ce-4d69-b117-2b86da51ee0c/?utm_source=chatgpt) (Liang et al., IEEE Transactions on Mobile Computing, 2026) proposes spatial tile hierarchies, bandwidth-adaptive quality selection, predictive prefetching and hierarchical caching. Consensus returned only the abstract and one citation for this record; its performance figures are therefore treated as author-reported claims, not independently reproduced evidence.
- [CityGaussian](https://arxiv.org/abs/2404.01133) (2024) is an established large-scene 3D Gaussian Splatting reference using divide-and-conquer training and LoD. It is useful as an offline reconstruction baseline, not a substitute for surveyed terrain or a feature-semantic 3D Tiles dataset.

**TSM decision:** continue using 3D Tiles 1.1 with explicit per-tile memory accounting for the authoritative geospatial scene. Evaluate Gaussian splats as a separate photorealistic, non-authoritative visual layer. Before adoption, require a stable public repository, verified license and patent terms, tiled/LOD output, incremental streaming, bounded GPU/CPU/disk caches, browser/device fallback, camera/CRS registration, source provenance, and side-by-side benchmarks on representative desktop and mobile devices. WebGPU's compute and storage-buffer features are promising, but device availability and limits must be probed at runtime; do not equate adapter limits with available VRAM.

## Codecs and delivery

| Technology | Compresses | TSM use |
|---|---|---|
| [AV1](https://aomedia.org/av1/) via [SVT-AV1](https://github.com/AOMediaCodec/SVT-AV1), [rav1e](https://github.com/xiph/rav1e), [libaom](https://aomedia.googlesource.com/aom/) or [dav1d](https://code.videolan.org/videolan/dav1d) | Video frames | Mature baseline for walkthroughs, time-lapse and training media; feature-detect browser decode support |
| [AV2 v1.0.0](https://av2.aomedia.org/v1.0.0/) / [AVM reference software](https://github.com/AOMediaCodec/avm/tree/v1.0.0) | Next-generation video frames | Specification and reference software released 2026-05-28; research candidate for future immersive/VR media. AVM code is BSD-3-Clause-Clear; separately review AOMedia patent licensing and browser decoder availability before distribution |
| [Draco](https://github.com/google/draco) | Mesh geometry attributes | GLB/3D Tiles geometry where exact decoder/extension is supported |
| [meshoptimizer](https://github.com/zeux/meshoptimizer) | Mesh index/vertex payload and GPU-friendly layout | Benchmark for fast decode and cache-friendly geometry |
| [KTX-Software / Basis Universal](https://github.com/KhronosGroup/KTX-Software) | Texture payload; mixed repository-wide licenses, including per-file third-party notices | KTX2 packaging and transcode to supported GPU texture formats; exclude the optional non-open-source ETC decoder component if building a strict OSS bundle |
| [FFmpeg](https://ffmpeg.org/) | Media container/transcoding framework; LGPL/GPL obligations depend on build flags and linked components | Optional local AV1 media packaging; pin build configuration and review codec patent terms |
| [libaom](https://aomedia.googlesource.com/aom/) | AV1 reference encoder/decoder; BSD-2-Clause plus AOM patent-license terms | Benchmark against SVT-AV1 and rav1e for offline media
| [PMTiles](https://github.com/protomaps/PMTiles) / [COG](https://www.cogeo.org/) | Geospatial tiles and raster delivery | Offline/range-readable imagery and vector/raster distribution |

AV1 and AV2 do not compress GLB geometry or PBR textures. AV2's published specification is not proof of widespread hardware decode support; use WebCodecs capability detection and keep AV1/H.264 fallback profiles. Do not use lossy video codecs for source rasters, survey data or hydraulic grids.

## Orthogonal GPU memory guard

Browser APIs do not reliably report total physical VRAM. TSM therefore uses estimated application GPU payloads (deduplicated geometry backing buffers, morph/instance/skeleton buffers, scene textures and mip levels) divided by a configurable TSM budget. The Babylon adapter also overrides the upstream per-tile byte-accounting gap through a cache plugin. These are explicitly not physical VRAM telemetry. FPS/frame-time and network downlink remain independent signals.

| State | Trigger | Action | Invariant |
|---|---|---|---|
| Normal | Below 70% of app budget | Normal quality | No source data mutation |
| Watch | 70–85% | Future scheduler should reduce prefetch/concurrency | Do not claim omitted data is absent |
| Soft limit | Above 85% | Existing state-word policy T→1 and C→0; existing FPS controller raises SSE under load | B and D remain untouched |
| Hard limit | Budget reached/exceeded | Stop admitting optional assets; future asset manager evicts unpinned LRU visual assets | Never delete source/evidence files |
| Device loss | WebGL context or WebGPU device lost | Stop dispatch, release owned resources, restore from scene manifest | Preserve provenance and source data |

The current branch implements active-scene geometry/texture estimation, explicit 512 MiB default app budget, JS heap diagnostic-only reporting and unknown-state behavior. Full LRU eviction, render-target accounting, device-tier profiling and real browser benchmark acceptance remain unimplemented follow-on work; do not mark them complete until wired and tested.

## CAD/BIM and Datasmith workflows

Datasmith is an Epic native Unreal integration, not an open-source library. Epic's Unreal Engine 5.9 supported-software matrix is version-specific:

| Application | UE Datasmith/CAD path | Current documentation note |
|---|---|---|
| Revit | Datasmith exporter; .udatasmith and Direct Link where supported | Epic lists 2016.3–2023 exporter versions; Autodesk manages the newer 2024+ plugin |
| ArchiCAD | Datasmith exporter | 23–28 in the UE 5.9 matrix; verify exact plugin/engine compatibility and test Direct Link separately |
| SketchUp Pro | Datasmith exporter and Direct Link | 2019–2025; preserve companion _Assets folder with .udatasmith |
| Rhino | Datasmith exporter and direct .3dm import | Up to Rhino 8 |
| 3ds Max | Datasmith exporter; Direct Link and Auto Sync are explicitly documented | 2016–2026; synchronize or export .udatasmith |
| Cinema 4D | Direct C4D importer | Production-ready in the UE matrix; do not infer Direct Link parity |
| SOLIDWORKS | Export Plugin to CAD importer (up to 2025) and a separate Direct Datasmith importer route (2020–2025) | Epic documents .udatasmith export and Direct Link preview; do not conflate the CAD and Datasmith importer paths |
| Navisworks | Datasmith exporter | 2019–2026; supported-apps matrix lists file import, not universal Direct Link |

A .udatasmith file must travel with its companion _Assets directory. Epic's UE 5.9 documentation labels Datasmith Direct Link Beta and advises caution before shipping; it supports incremental geometry updates but is not a universal production guarantee. Direct Link, Auto Sync, camera synchronization and file import are different capabilities and vary by application/version. The current UE matrix should be checked against the actual TSM Unreal target before installing exporters. Epic also documents Datasmith metadata as geometry-only and read-only in the editor, with imported keys and values represented as strings. TSM must therefore map, type-check and validate Datasmith properties before they can populate semantic feature metadata or the B/D/C/T/S/R state word.

Recommended open interchange boundary:
- IFC/IFCZIP (buildingSMART) + [IfcOpenShell](https://github.com/IfcOpenShell/IfcOpenShell) for BIM property/relationship preservation; review LGPL and component notices.
- STEP AP203/AP214/AP242 for mechanical CAD exchange where appropriate.
- [CityJSON](https://www.cityjson.org/) for semantic 3D city objects.
- [OpenUSD](https://github.com/PixarAnimationStudios/OpenUSD) for native/DCC scene assembly.
- glTF/GLB for browser delivery.
- Optional [FreeCAD](https://github.com/FreeCAD/FreeCAD) for local CAD conversion after dependency/license review.

Every conversion must preserve source identity, semantic properties, CRS, vertical datum, units, axis order, origin/transform, source hash and conversion version. Geometry parsing alone is not a successful BIM import if property sets or georeferencing are lost.

## Babylon.js migration target and non-negotiable compatibility gates

The user-directed browser 3D runtime target is **Babylon.js**, while MapLibre remains the geospatial base-map and source-layer viewport. New 3D scene, asset, vegetation, vehicle, crowd, material, and water-rendering work must target Babylon.js; do not add new Three.js-only features. The existing MapLibre/Three.js 3D Tiles adapter is migration debt until the Babylon path passes the acceptance gates below.

### Verified upstream capabilities

- NASA-AMMOS 3D Tiles Renderer 0.5.4 ships a Babylon adapter at \`3d-tiles-renderer/babylonjs\`, with \`TilesRenderer\`, a Babylon GLTF loader, and a \`TilesFadePlugin\`. Its package declares optional peer dependencies on \`@babylonjs/core\` and \`@babylonjs/loaders\`; the fade plugin requires Babylon.js 9.26.1 or later.
- The Babylon renderer requires a right-handed scene. Its current README documents important limitations: axis-aligned bounding-box frustum tests instead of OBBs, no 3D Tiles \`boundingRegion\`, limited tile caching, and no I3DM or PNTS support.
- The current Babylon renderer's \`calculateBytesUsed(tile)\` implementation returns the constant \`1\` (source: \`src/babylonjs/renderer/tiles/TilesRenderer.js\`). This is not acceptable for TSM's memory budget or LRU policy; implement real per-tile geometry/texture accounting before production adoption.
- The upstream \`EXT_mesh_features\` / \`EXT_structural_metadata\` implementation is in the Three.js plugin path. The Babylon adapter does not currently provide an equivalent metadata plugin. TSM must port feature IDs, property tables, and the TSM B/D/C/T/S/R state-word contract before replacing the current renderer.
- The existing TSM tile adapter applies validated feature metadata, per-feature material degradation, and occlusion behavior. These semantics must remain invariant across the migration; do not silently fall back to object-wide metadata or fabricated feature IDs.

### Target integration

1. Use Babylon.js \`Engine\`, \`Scene\`, \`PBRMaterial\`, \`NodeMaterial\`, and the local \`3d-tiles-renderer/babylonjs\` package entry. Keep all Babylon packages locally bundled; do not load engine code from the Babylon CDN in production.
2. Keep MapLibre responsible for authoritative geospatial basemaps, source layers, camera location context, and map interaction. Use an explicit WGS84/ECEF/ENU transform contract to synchronize the Babylon camera and local engineering frame; never treat EPSG:3857 display coordinates as engineering coordinates.
3. Port \`EXT_mesh_features\` and \`EXT_structural_metadata\` into a tested Babylon glTF loader extension. Preserve feature ID → property-table row → stateWord identity and per-feature materials.
4. Replace the upstream constant tile byte estimate with deduplicated vertex/index/instance/morph/skeleton buffers and texture/mipmap accounting. Feed the same explicit TSM GPU payload budget and telemetry policy; browser physical VRAM remains unknown.
5. Validate bounding-volume behavior and LRU eviction against TSM's actual 3D Tiles 1.1 outputs. Add OBB and \`boundingRegion\` support if the committed datasets require them. Confirm whether I3DM/PNTS are present before treating their absence as acceptable.
6. Only after Babylon passes desktop/mobile visual, feature metadata, state-word, camera/CRS, memory-pressure, tile eviction, context-loss, and teardown acceptance may the legacy Three.js adapter be retired.

### Scene dressing and environmental systems

- **Materials and textures:** Babylon PBR materials and Node Material Editor support physically based and node-authored materials; use glTF metallic-roughness conventions and local KTX2/Basis textures with license and color-space metadata.
- **Foliage and 3D grass:** use thin instances for repeated grass/trees and a local procedural vegetation mesh/material pipeline. Babylon's procedural Grass texture is a texture primitive, not a complete 3D grass asset; geometry still needs instancing and wind animation.
- **Water:** Babylon's WaterMaterial supplies reflective/refractive presentation. It is not a hydraulic solver. Physical water extents, depths, and velocities must be driven by validated HEC-RAS/SWMM outputs and their CRS/vertical-datum provenance.
- **Crowds and vehicles:** use SUMO for reproducible pedestrian/traffic trajectories and Recast Navigation/DetourCrowd for bounded local agent navigation; render repeated agents with thin instances. CARLA remains an optional native sensor/vehicle simulation lab, not a browser dependency.
- **Lighting and shadows:** use Babylon scene lights, shadow generators, environment textures, and PBR image-based lighting. Treat weather and sun controls as visual settings unless linked to authoritative observations and model boundary conditions.

### Official implementation references

- [3D Tiles Renderer Babylon.js adapter](https://github.com/NASA-AMMOS/3DTilesRendererJS/tree/master/src/babylonjs/renderer)
- [Babylon.js PBR materials](https://doc.babylonjs.com/features/featuresDeepDive/materials/using/introToPBR)
- [Babylon.js Node Material](https://doc.babylonjs.com/features/featuresDeepDive/materials/node_material)
- [Babylon.js Water Material](https://doc.babylonjs.com/toolsAndResources/assetLibraries/materialsLibrary/waterMat)
- [Babylon.js procedural textures](https://doc.babylonjs.com/features/featuresDeepDive/materials/using/proceduralTextures)
- [Babylon.js thin instances](https://doc.babylonjs.com/features/featuresDeepDive/mesh/copies/thinInstances)

## Research evidence and design implications

This section separates measured results and paper claims from TSM engineering decisions. Preprints are not treated as independent validation, and reported performance is not generalized beyond each study's hardware, datasets, and test protocol.

### Web mapping, 3D Tiles 1.1 and semantic tiling

- [Seto et al., Assessment of Display Performance and Comparative Evaluation of Web Map Libraries for Extensive 3D Geospatial Data (arXiv:2602.23660)](https://arxiv.org/abs/2602.23660) compares CesiumJS and MapLibre GL JS with 3D Tiles 1.1, Mapbox Vector Tiles, and deck.gl on PLATEAU building models and VIRTUAL SHIZUOKA point clouds. In the reported setup, MapLibre MVT building display achieved FCP 0.8 s and TBT 0 ms; MapLibre + deck.gl point-cloud display reported TBT below 3 ms, while the CesiumJS point-cloud configuration reported 21,357 ms for the 10 km grid. These are study-specific Lighthouse results, not a universal renderer ranking. TSM should benchmark its own Posey County tiles and point-cloud workloads on identical devices and camera paths.
- [Usta et al., Visualization of Urban Digital Twins on the web with attribute-driven adaptive tiling (Environmental Modelling & Software, 2026, DOI 10.1016/j.envsoft.2026.106863)](https://doi.org/10.1016/j.envsoft.2026.106863) describes a CityJSON-to-3D-Tiles-1.1 pipeline with a WebGPU viewer, attribute-prioritized tiling, implicit tiling, and glTF 2.0 feature/structural metadata. The design is closely aligned with TSM's semantic state-word approach: prioritize the attributes needed by a view, but preserve feature identity and interoperable metadata in the tileset rather than baking semantics into colors alone.

### Photogrammetry, NeRF and Gaussian Splatting

- [Maikos et al., Large-scale Photorealistic Outdoor 3D Scene Reconstruction from UAV Imagery Using Gaussian Splatting Techniques (arXiv:2602.20342)](https://arxiv.org/abs/2602.20342) presents an end-to-end UAV pipeline with RTMP video, timestamped sensor fusion, camera-pose estimation, SfM/MVS initialization, 3D Gaussian Splatting optimization, and WebSocket delivery of incremental updates. The paper reports visual-quality results within 4–7% of its high-fidelity offline references. Its evaluation is a visual/novel-view reconstruction result; it does not establish survey-grade horizontal or vertical accuracy for engineering terrain or hydraulic boundaries.
- [Dahal et al., Gaussian Splatting for Real-Time Scene Reconstruction: Methods, Systems, and Trade-offs (arXiv:2610.17513)](https://arxiv.org/abs/2610.17513) surveys pruning, quantization, hierarchical LoD, streaming and memory management. Its reported examples include approximately 90% Gaussian/serialized-byte reduction for PUP 3D-GS and 92.66% model-size reduction for Compact3D on the survey's shared baseline. The survey also shows that fewer Gaussians do not automatically mean higher frame rates: visibility, projected footprint, memory access and rasterizer implementation remain important. It recommends task-specific end-to-end timing because papers often report only a fast sub-stage rather than capture-to-render latency.
- [Digital Twin Generation from Visual Data: A Survey (arXiv:2504.13159)](https://arxiv.org/abs/2504.13159) describes convergence toward hybrid systems combining explicit geometry and semantics with neural representations. It identifies unresolved conversion between learned representations and standard formats such as USD/glTF/meshes, and continuing gaps in physically consistent lighting/materials and temporal/semantic consistency.

### TSM decisions derived from this evidence

1. **Engineering truth remains explicit and georeferenced.** Surveyed terrain, LiDAR, 3D Tiles 1.1, CityJSON/IFC, feature IDs, property tables, CRS, vertical datum and source provenance remain authoritative. NeRF/3DGS output is a visual-context layer until independently checked against GCPs, control networks and reference surfaces.
2. **Keep hybrid geometry and appearance separate.** Use Babylon.js for interactive geospatial meshes and PBR materials; evaluate Gaussian splats as an optional appearance layer. Do not use splat opacity, view-dependent color or inferred geometry as a substitute for building feature IDs, terrain breaklines, flood extents or hydraulic model results.
3. **Benchmark by workload, not brand.** Compare MapLibre + MVT for semantic building layers, deck.gl for dense point clouds, and the Babylon/Cesium 3D Tiles paths for immersive geometry. Use the same device matrix, data, camera path, cache state and test duration.
4. **Measure the whole pipeline.** Record FCP, LCP, Speed Index, TBT, INP, steady-state FPS, p50/p95 frame time, tile download and parse latency, cache bytes, estimated geometry/texture allocations, network downlink, device/browser/GPU backend and whether the run was cold or warm cache.
5. **Bound memory and degrade by semantic priority.** Use byte-accounted LRU caches, screen-space-error/LoD selection, progressive loading, and the TSM B/D/C/T/S/R policy. Do not equate browser heap, WebGPU adapter limits or application allocation estimates with physical VRAM.
6. **Keep live video and scene delivery separate.** For UAV or field-capture workflows, evaluate RTMP/WebSocket or equivalent telemetry/video transport independently from tile delivery. Compare AV1 encoders with H.264/H.265 based on hardware support, latency, bitrate, decoder availability and licensing; use browser WebCodecs when supported rather than bundling a software decoder into the scene renderer.
7. **Photogrammetry acceptance requires geospatial QA.** Preserve raw imagery, camera calibration/poses, GCPs, CRS and vertical datum; report checkpoint residuals, reprojection error, point density, completeness, and mesh/DSM/DTM accuracy before publishing derived tiles.

## Implementation sequence

1. Correct false VRAM telemetry and test scene-allocation estimation plus B/D invariance.
2. Complete the Scene Studio route and expose only controls wired to existing renderer capabilities; label visual-only effects.
3. Build a local asset manifest with license/source hashes and DERIVED/AUTHORITATIVE classification.
4. Implement isolated ODX/WebODM, COLMAP/OpenMVS and MicMac adapters with GCP/CRS/vertical-datum gates; evaluate OpenSplat only as a tiled, non-authoritative visual branch.
5. Implement IFC/CityJSON/STEP intake with property/coordinate preservation tests.
6. Benchmark KTX2 and Draco/Meshopt against the current 3D Tiles renderer and browser matrix.
7. Evaluate crowd, vehicle, foliage and water simulation as bounded scene layers.
8. Finish Babylon metadata/state-word parity, OBB and cache validation, camera/CRS synchronization, and desktop/mobile acceptance; then retire the Three.js adapter. Keep Unreal as an optional native path.

## Primary references

- [Epic Datasmith supported software and file types](https://dev.epicgames.com/documentation/unreal-engine/datasmith-supported-software-and-file-types)
- [Epic Datasmith Direct Link](https://dev.epicgames.com/documentation/unreal-engine/using-datasmith-direct-link-in-unreal-engine)
- [Epic Datasmith metadata](https://dev.epicgames.com/documentation/unreal-engine/using-datasmith-metadata-in-unreal-engine) — UE 5.9 docs mark Direct Link Beta
- [Epic 3ds Max Direct Link and Auto Sync](https://dev.epicgames.com/documentation/unreal-engine/using-direct-link-to-synchronize-3ds-max-and-unreal-engine)
- [Epic SOLIDWORKS Datasmith workflow](https://dev.epicgames.com/documentation/unreal-engine/using-datasmith-with-solidworks-in-unreal-engine)
- [MDN GPUAdapter limits](https://developer.mozilla.org/en-US/docs/Web/API/GPUAdapter/limits) — capability limits are tiered, not physical memory telemetry
- [Recast Navigation](https://github.com/recastnavigation/recastnavigation)
- [Eclipse SUMO](https://github.com/eclipse-sumo/sumo)
- [CARLA license and simulator](https://github.com/carla-simulator/carla)
- [Open3D](https://github.com/isl-org/Open3D)
- [Epic Lumen](https://dev.epicgames.com/documentation/unreal-engine/lumen-global-illumination-and-reflections-in-unreal-engine)
- [Epic Path Tracer](https://dev.epicgames.com/documentation/unreal-engine/path-tracer-in-unreal-engine)
- [Blender Cycles](https://github.com/blender/blender)
- [Mitsuba 3](https://github.com/mitsuba-renderer/mitsuba3)
- [OSPRay](https://github.com/RenderKit/OSPRay)
- [Intel Embree](https://github.com/RenderKit/embree)
- [OpenDroneMap docs](https://docs.opendronemap.org/)
- [COLMAP docs](https://colmap.github.io/)
- [OpenMVG docs](https://openmvg.readthedocs.io/)
- [Nerfstudio docs](https://docs.nerf.studio/)
- [MicMac repository](https://github.com/micmacIGN/micmac)
- [Khronos glTF](https://www.khronos.org/gltf/)
- [KTX-Software](https://github.com/KhronosGroup/KTX-Software)
- [WebGPU specification](https://www.w3.org/TR/webgpu/)
- [MDN video codec guide](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Video_codecs)

## Explicit non-claims

This research does not install external tools, import third-party assets, certify reconstructed elevations, enable a new renderer, or certify a BIM/geospatial transformation. All candidates remain subject to exact-version license review, dependency/SBOM review, reproducible tests and human engineering approval.
