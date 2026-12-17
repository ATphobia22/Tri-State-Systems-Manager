# Binary Data & RPC Profiles (Tri-State Systems Manager)

TSM keeps its data and RPC stack lean, typed, and 100% open-source (`MIT`, `Apache-2.0`, `BSD-3-Clause`). Only tools that solve an active bottleneck for the 4D Tri-State River Valley digital twin are adopted.

## Active & Recommended Profiles

| Profile | Format / Tool | License | Role in TSM |
| --- | --- | --- | --- |
| **Control Plane & Provenance** | [Protocol Buffers](https://github.com/protocolbuffers/protobuf) via `@bufbuild/protobuf` | BSD-3-Clause / Apache-2.0 | Active schemas in `tsm-console/proto/`: `openmi.proto` (`QuantityValueSet`, `SpatialReference`, `payload_sha256`), `engineering.proto`, and `evidence_artifact.proto`. Also covers offline Meshtastic telemetry. |
| **Bulk 3D / 4D Arrays (Candidate)** | [FlatBuffers](https://github.com/google/flatbuffers) | Apache-2.0 | Transitive in `tsm-console/package-lock.json`. Target zero-copy binary format for large USGS 3DEP/COPC grids, 2.55M Indiana DNR `NAVD88` Flood Elevation Points, and 2D/4D hydraulic time steps on low-spec community hardware. |
| **Optional RPC Smoke Testing** | [grpcurl](https://github.com/fullstorydev/grpcurl) | MIT | Optional CLI verification for future gRPC / ConnectRPC endpoints exposing `openmi.proto` (per `tsm-console/server/QUILL-AND-BUF-RPC.md`). |
| **Architecture Diagrams (Reference)** | [drawio-skill](https://github.com/Agents365-ai/drawio-skill) | MIT | Reference tooling to project `.proto`, OpenAPI, and PostGIS SQL schemas into editable `.drawio` diagrams for community and PE review. |

## Deliberately Not Adopted

- **`protobufjs/protobuf.js`:** Not adopted as primary runtime because TSM already standardizes on `@bufbuild/protobuf` (`buf lint`, `buf generate`, `buf breaking`) in `tsm-console/server/QUILL-AND-BUF-RPC.md`.
- **`go-kratos/kratos`:** Not adopted because TSM runs Python/FastAPI and TypeScript/Node; introducing a Go microservices framework would fragment the stack without solving a current need.
