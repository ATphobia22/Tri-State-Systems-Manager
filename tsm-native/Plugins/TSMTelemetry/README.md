# TSM Telemetry

The runtime plugin exposes an Unreal HTTP client for the platform-neutral TSM text-search API.

## Runtime contract

- Configure an HTTPS API base URL. Plain HTTP is accepted only for localhost development.
- Inject an optional short-lived Bearer token from the runtime identity provider; never compile credentials into the plugin.
- Call `FTSMTelemetryClient::Search` with a validated query, optional 8-digit USGS site number, ISO-8601 timezone-aware date bounds, WGS84 bounding box, and the allowlisted `idnr_floodways` or `parcels` spatial layer.
- The client posts to `/api/v1/telemetry/search/text` and returns the JSON response body. PostgreSQL/PostGIS authorization filters are applied server-side before TurboVec scoring.
- The returned payload preserves gage datum, quality, station-datum gate, source hashes, and NOAA flood categories. Unreal must not reinterpret 00065 as NAVD88 water-surface elevation.

## Build

The module uses Unreal Engine's Core, CoreUObject, Engine, HTTP, Json, and JsonUtilities modules. Enable the plugin in the host project's `.uproject` and build against the exact supported Unreal Engine installation. This repository does not include an Unreal Engine installation or a registered UE build runner, so native compilation and runtime HTTP verification remain an external release gate.

## Files

- `Source/TSMTelemetry/Public/ITsmTelemetryFeed.h`: engine-neutral feed interface.
- `Source/TSMTelemetry/Public/TSMTelemetryClient.h`: typed search options and async client contract.
- `Source/TSMTelemetry/Private/TSMTelemetryClient.cpp`: HTTPS transport, request validation, JSON serialization, response limits, and completion callback.
- `Source/TSMTelemetry/TSMTelemetry.Build.cs`: module dependencies.
