# Swift SDK and library adoption review

**Review date:** 2026-12-13  
**Repository:** `ATphobia22/Tri-State-Systems-Manager`  
**Targets:** standalone iOS Swift app and Unreal/native TSM  
**Disposition:** candidate review; no third-party runtime package is considered adopted by this document.

## Architectural constraints

The iOS product is `apps/ios-operator-cinematic`, a native SwiftUI/SceneKit iOS 17+ application whose SwiftPM manifest currently declares Swift tools 5.9 and no external package dependencies. TSM now targets online-first operation with local fallback; the Unreal product remains C++/Unreal Engine 5.8. Live API access must use configured HTTPS service boundaries, provenance and authorization. Local evidence, scene and data workflows must remain available during connectivity loss. Neither target should gain a mandatory hosted-service dependency, WebView, or browser runtime merely because an SDK is listed here.

A package may be:
- **Adopt**: useful native library with a clear local/offline role and acceptable license.
- **Optional adapter**: useful only when the corresponding external service or user-facing capability is enabled.
- **Build/test only**: development or CI dependency, not shipped in the application.
- **Do not add yet**: ambiguous identity, obsolete/weakly maintained, unsuitable platform, or no demonstrated requirement.

All candidate dependencies still require a release tag, immutable commit, transitive dependency resolution, source/artifact hashes, SPDX/SBOM entry, full license and notice capture, vulnerability review, platform build and tests before adoption.

## Candidate register

| Requested name | Canonical upstream / license | TSM disposition |
|---|---|---|
| Pow | [EmergeTools/Pow](https://github.com/EmergeTools/Pow) — MIT | **Adopt candidate, iOS UI only.** SwiftUI transitions/change effects. Do not animate safety-critical status in a way that obscures or delays it. Not an Unreal dependency. |
| Publishable | Exact upstream not identified from this name alone. | **Blocked.** Need the exact Git URL or package product name. Do not infer a package or license. |
| RevenueCat | [RevenueCat/purchases-ios](https://github.com/RevenueCat/purchases-ios) — MIT | **Optional adapter only.** StoreKit subscriptions/entitlements for an actual paid iOS offering. Requires RevenueCat account/project and service configuration; app must retain offline read-only operation. |
| Queue | Ambiguous. Candidates include [dimasusername/Queue](https://github.com/dimasusername/Queue) — BSD-3-Clause, and [dfed/swift-async-queue](https://github.com/dfed/swift-async-queue) — MIT. | **Blocked pending identity.** Prefer Swift structured concurrency/AsyncChannel or a bounded in-house queue if the need is only task ordering. |
| Sentry | [getsentry/sentry-cocoa](https://github.com/getsentry/sentry-cocoa) — MIT | **Optional diagnostics adapter.** Off by default in offline mode; require explicit consent/configuration, PII scrubbing, data minimization, retention policy and network-failure isolation. |
| SimpleKeychain | [auth0/SimpleKeychain](https://github.com/auth0/SimpleKeychain) — MIT | **Adopt candidate, iOS only.** Use only for secrets that genuinely need persistence; prefer Apple Keychain/Security APIs if the wrapper adds no material value. Never store server secrets in the app. |
| Sovran | [segmentio/Sovran-Swift](https://github.com/segmentio/Sovran-Swift) — MIT | **Evaluate, do not add by default.** State-management library with a small release history; compare against native Observation and actor-isolated state already available to the app. |
| Statsig SDK | [statsig-io/statsig-kit](https://github.com/statsig-io/statsig-kit) — ISC | **Optional hosted feature-flag/experimentation adapter.** No mandatory remote flag fetches; use local deterministic defaults and prohibit remote flags from changing engineering calculations or evidence status. |
| Stripe | [stripe/stripe-ios](https://github.com/stripe/stripe-ios) — MIT; repository contains additional Apache-2.0 licensed components | **Optional payment adapter only.** Requires a real payment use case, backend integration and payment compliance review. Never handle secret keys or trust client-side payment state as authoritative. |
| STTextKitPlus | [krzyzanowskim/STTextKitPlus](https://github.com/krzyzanowskim/STTextKitPlus) — BSD-3-Clause | **Adopt candidate, iOS authoring/report UI only.** TextKit 2 helpers; validate iOS 17 deployment and exact APIs against the selected release. |
| SVGView | [exyte/SVGView](https://github.com/exyte/SVGView) — MIT | **Evaluate, iOS asset renderer only.** Its own documentation describes SVG standards coverage as incomplete; use only reviewed local SVG assets, not untrusted user/network SVG. |
| swift-async-algorithms | [apple/swift-async-algorithms](https://github.com/apple/swift-async-algorithms) — Apache-2.0 | **Adopt candidate.** Useful for AsyncSequence debounce/throttle/merge and bounded channels; test cancellation, back-pressure and actor isolation. |
| swift-case-paths | [pointfreeco/swift-case-paths](https://github.com/pointfreeco/swift-case-paths) — MIT | **Adopt candidate, optional.** Enum case navigation/composition; no direct Unreal integration. |
| cmark-gfm | [swiftlang/swift-cmark](https://github.com/swiftlang/swift-cmark) — BSD-2-Clause for cmark/cmark-gfm code | **Build/runtime candidate only if Markdown rendering is needed.** Prefer [swift-markdown](https://github.com/swiftlang/swift-markdown) as the Swift AST layer; preserve cmark's separate BSD notices. |
| switt-collections | Typo corrected to [apple/swift-collections](https://github.com/apple/swift-collections) — Apache-2.0 | **Adopt candidate.** Deque, ordered collections and other value-type data structures. Latest package releases may require a newer Swift toolchain than the app's current Swift tools 5.9 manifest. |
| swift-concurrency-extras | [pointfreeco/swift-concurrency-extras](https://github.com/pointfreeco/swift-concurrency-extras) — MIT | **Build/test candidate first.** Useful test clocks and concurrency helpers; keep test-only facilities out of shipped product unless a production API is explicitly needed. |
| swift-custom-dump | [pointfreeco/swift-custom-dump](https://github.com/pointfreeco/swift-custom-dump) — MIT | **Test/dev only.** Improve readable diagnostics and snapshots; no runtime requirement. |
| swift-http-types | [apple/swift-http-types](https://github.com/apple/swift-http-types) — Apache-2.0 | **Optional transport-boundary candidate.** Typed HTTP request/response primitives; only needed for a separately approved network adapter. |
| swift-issue-reporting | [pointfreeco/swift-issue-reporting](https://github.com/pointfreeco/swift-issue-reporting) — MIT | **Test/dev candidate.** Structured issue reporting in tests and developer workflows; production reporting must remain local-first and non-blocking. |
| swift-log | [apple/swift-log](https://github.com/apple/swift-log) — Apache-2.0 | **Adopt candidate if logging abstraction is required.** Configure a local sink by default, redact sensitive fields and never require remote log shipping. |
| swift-markdown | [swiftlang/swift-markdown](https://github.com/swiftlang/swift-markdown) — Apache-2.0 with Runtime Library Exception; depends on cmark-gfm (BSD-2-Clause) | **Adopt candidate for native Markdown parsing/rendering.** Capture both package and parser notices. Current upstream manifest uses Swift tools 6.2; this is a toolchain compatibility gate. |
| swift-nio-http2 | [apple/swift-nio-http2](https://github.com/apple/swift-nio-http2) — Apache-2.0 | **Do not add to iOS app by default.** Server/networking stack with a transitive SwiftNIO dependency graph; only use in a dedicated service/transport where HTTP/2 control is actually required. |
| swift-numerics | [apple/swift-numerics](https://github.com/apple/swift-numerics) — Apache-2.0 | **Evaluate for numerical worker only.** Do not substitute it for TSM's explicit engineering unit/datum/provenance contracts or validated hydraulic calculations. |
| swift-openapi-generator | [apple/swift-openapi-generator](https://github.com/apple/swift-openapi-generator) — Apache-2.0 | **Build-time only, optional.** Generate clients for approved service boundaries; generated clients must not make core simulation network-dependent. |
| swift-openapi-runtime | [apple/swift-openapi-runtime](https://github.com/apple/swift-openapi-runtime) — Apache-2.0 | **Optional adapter runtime** paired with generator; transport remains explicit and disabled unless user invokes a supported live-data feature. |
| Opus | [xiph/opus](https://github.com/xiph/opus) — BSD-3-Clause, with separate royalty-free patent grant and patent-litigation condition | **Optional media/voice codec worker.** Not a general app dependency. Retain copyright/disclaimer and patent-license materials; benchmark CPU, latency and platform codec availability. |
| SwiftProtobuf | [apple/swift-protobuf](https://github.com/apple/swift-protobuf) — Apache-2.0 with Runtime Library Exception | **Adopt candidate for schema-defined interchange.** Use only where protobuf schemas already exist or are justified; pin compiler/plugin and runtime together. |
| swift-snapshot-testing | [pointfreeco/swift-snapshot-testing](https://github.com/pointfreeco/swift-snapshot-testing) — MIT | **Test-only candidate.** Use for stable SwiftUI view snapshots with explicit OS/device baselines; do not make snapshots the sole functional acceptance test. |
| swift-tagged | [pointfreeco/swift-tagged](https://github.com/pointfreeco/swift-tagged) — MIT | **Adopt candidate, optional.** Strongly typed identifiers; use domain-specific wrappers for units, CRS and vertical datum rather than relying on tags alone. |
| SwiftCSV | [swiftcsv/SwiftCSV](https://github.com/swiftcsv/SwiftCSV) — MIT | **Evaluate, not preferred for large datasets.** Upstream's latest indexed release is old; benchmark memory and parser correctness against streaming CSV ingestion before selection. |
| vgs-collect-ios | [verygoodsecurity/vgs-collect-ios](https://github.com/verygoodsecurity/vgs-collect-ios) — MIT | **Optional payment-data adapter only.** Sensitive payment collection/vault boundary; requires VGS account/service, PCI/security review and a clear payment requirement. |
| WebRTC SDK | Ambiguous distribution. Candidate binary distribution [stasel/WebRTC](https://github.com/stasel/WebRTC) has an unknown package-level license classification; its README points to upstream WebRTC license and provides prebuilt binaries. | **Blocked pending artifact provenance.** Prefer building from official WebRTC source for a reproducible binary; capture WebRTC license, third-party notices, exact Chromium/WebRTC commit and artifact SHA-256. |
| Yams | [jpsim/Yams](https://github.com/jpsim/Yams) — MIT | **Adopt candidate for YAML configuration/import tooling.** Keep parser limits, schema validation and source provenance; YAML is not trusted merely because it parses. |

## Platform and product integration map

### iOS Swift target
Potentially useful local/native packages: Pow, SimpleKeychain, STTextKitPlus, SVGView (after SVG coverage/security tests), swift-async-algorithms, swift-case-paths, swift-collections, swift-log, swift-markdown/cmark-gfm, SwiftProtobuf, swift-tagged, Yams. Test/development-only candidates: swift-concurrency-extras, swift-custom-dump, swift-issue-reporting, swift-snapshot-testing. Queue/Sovran require a measured gap against native Swift concurrency/Observation.

### Optional hosted-service adapters
RevenueCat, Sentry, Statsig, Stripe and VGS Collect are not foundational dependencies. Implement each behind a protocol with a no-op/local implementation, explicit opt-in configuration, keychain-backed user credentials where appropriate, redacted telemetry, bounded retries and a hard offline fallback. No service API key, secret, account, product, payment flow or analytics collection is assumed to exist.

### Native Unreal / C++ target
Do not add SwiftPM libraries to Unreal. Use Unreal-native equivalents or isolated native C/C++ libraries only where there is a concrete requirement:
- Queue/concurrency: Unreal task graph, Tasks and bounded thread-safe queues.
- Logging: Unreal logging/structured local diagnostics.
- Markdown/SVG: build-time conversion to reviewed, packaged native assets; runtime parsing only after a security/format need is proven.
- Opus/WebRTC: separate, version-pinned communications/media module with upstream notices and platform builds; do not add merely for feature parity.
- Protobuf: generated C++ bindings only if a stable protobuf wire contract is selected across services/platforms.
- Numerical functions: preserve the platform-neutral TSM engineering core and its units, datum, validation and source provenance.

## Mandatory compatibility and release gates

1. **Toolchain:** establish the actual Xcode/Swift compiler matrix first. The app's current manifest is Swift tools 5.9; do not silently move it to Swift 6.2 because a transitive package's current main branch requires it. Select compatible tagged releases or schedule an explicit toolchain upgrade.
2. **No blanket SDK import:** use only direct package products needed by a concrete feature; avoid redundant concurrency, state, logging, parsing and networking frameworks.
3. **Licenses:** acquire full upstream LICENSE/NOTICE files at the exact selected tag/commit; recursively inventory transitive dependencies and embedded binary notices. For Swift.org repositories, preserve Apache-2.0 Runtime Library Exception and CONTRIBUTORS/NOTICE requirements where present.
4. **Supply chain:** immutable tags plus resolved commit SHA, package checksum/artifact SHA-256, SPDX identifier, SBOM, provenance and vulnerability scan.
5. **Privacy/security:** service SDKs off by default; consent, retention, deletion, PII scrubbing, credential isolation, and network failure tests.
6. **Acceptance:** Swift unit tests, iOS simulator build/test, supported-device smoke tests, concurrency/cancellation tests, import fuzzing for SVG/Markdown/YAML/CSV/protobuf, offline-mode tests, and Unreal platform builds for any C/C++ integration.
7. **No release claim:** this review does not claim packages have been downloaded, built, linked, or tested. Those require a macOS/Xcode build environment and target-specific native toolchains.

## Decisions needed to clear blocked entries

- Supply the canonical package URL for **Publishable**.
- Confirm whether **Queue** means `dimasusername/Queue`, `dfed/swift-async-queue`, Vapor Queues, or another package.
- Confirm whether **WebRTC SDK** means official WebRTC source build, Stasel's binary distribution, Cloudwebrtc specs, or LiveKit's Swift client.
