# TSM third-party dependency review — Google/Firebase, rendering, editor and Swift toolchain batch

**Review date:** 2026-12-13  
**Targets:** iOS 17+ SwiftUI/SceneKit app and Unreal Engine 5.8 native application  
**Status:** architecture and license triage; no packages in this batch are represented as downloaded, linked, or build-verified.

## Executive decision

Do not install this list as one dependency bundle. It mixes (1) transitive Firebase implementation components, (2) optional cloud-service SDKs, (3) web-only renderers, (4) native iOS UI libraries, (5) code-editor/parser frameworks, (6) build/test tooling, and (7) assets/themes. Adding every item would enlarge the attack surface, binary size, privacy footprint and maintenance burden without improving TSM's online-first workflow or its local fallback.

The iOS target currently declares Swift tools 5.9 and no external package dependencies. The Unreal application is C++/UE 5.8. SwiftPM packages must not be linked into Unreal. The authoritative simulation, evidence, geospatial and engineering-calculation paths remain native/offline. Optional service adapters must not be prerequisites for startup, calculation, viewing packaged evidence or operating in disconnected environments.

## Candidate dispositions

| Requested item | Canonical source / license assessment | TSM disposition |
|---|---|---|
| Acknowledgements | Not a runtime dependency. Treat as the generated third-party acknowledgements/notices surface. | **Required deliverable.** Generate from resolved package graph, binary SDK notices, embedded assets/fonts and transitive licenses. Include in app Settings > Open-source notices and packaged distribution. |
| abseil | Google Abseil C++ — Apache-2.0. Firebase's Apple SDK uses a separately distributed Abseil binary package. | **Transitive only** when a selected Google SDK requires it. Do not add direct Abseil to the iOS app or UE executable without a concrete C++ use case. |
| AccessibilitySnapshot | Name is ambiguous; no unique upstream/package identity established. | **Blocked.** Prefer XCTest accessibility audits and a maintained snapshot tool after identifying the intended package. |
| Apollo | [apollographql/apollo-ios](https://github.com/apollographql/apollo-ios) — MIT. | **Optional API client** only if a defined GraphQL service is approved. TSM currently has no identified GraphQL contract; no direct adoption. |
| AppCheck | [google/app-check](https://github.com/google/app-check) / Firebase App Check Apple SDK — Apache-2.0. | **Optional security adapter** for protected Firebase resources only. App Attest/DeviceCheck and server enforcement require backend configuration. Not a substitute for authentication/authorization or local data validation. |
| BlurUIKit | Exact upstream/package identity not confirmed. | **Blocked.** Prefer native SwiftUI materials/visual effects or UIKit blur APIs unless an exact package and feature gap are supplied. |
| Firebase | [firebase/firebase-ios-sdk](https://github.com/firebase/firebase-ios-sdk) — Apache-2.0; use of Firebase services is separately governed by Firebase terms. | **Do not adopt wholesale.** Consider only an explicit product need (e.g. Crashlytics, Auth, Firestore). Keep all services optional, consent-aware and unavailable-network safe. No Firebase analytics/remote config in engineering evidence paths. |
| GoogleAdsOnDeviceConversion | Google Ads On-Device Conversion SDK is distributed as a Google SDK binary and has product/service-specific terms; do not treat the binary as ordinary Apache-licensed open-source code solely because a third-party notice lists it. | **Reject for TSM core.** Advertising conversion measurement has no operational engineering benefit and creates unnecessary privacy/data-processing scope. |
| GoogleAppMeasurement | Google measurement binary distributed under Google SDK terms; not a normal open-source source package. | **Reject for TSM core.** No advertising/analytics need established. If ever proposed, legal/privacy approval and exact binary terms required. |
| GoogleDataTransport | [google/GoogleDataTransport](https://github.com/google/GoogleDataTransport) — Apache-2.0. | **Transitive only** for Firebase/Google SDKs. Not a standalone product capability. |
| GoogleUtilities | [google/GoogleUtilities](https://github.com/google/GoogleUtilities) — Apache-2.0. Upstream describes it as utilities for Firebase/Google SDKs and not directly supported for unrelated library use. | **Transitive only.** Do not depend on it for general-purpose application code. |
| gRPC | [grpc/grpc](https://github.com/grpc/grpc) and Google iOS binary distribution — Apache-2.0, with bundled third-party notices (including BoringSSL/Abseil as applicable). | **Optional service transport only.** Prefer REST/HTTP APIs unless streaming/RPC semantics are justified. If selected, pin source or binary provenance and include all bundled notices. |
| gtm-session-fetcher | [google/gtm-session-fetcher](https://github.com/google/gtm-session-fetcher) — Apache-2.0. | **Transitive only** for Google SDK integrations. Do not use as a general networking dependency when URLSession suffices. |
| InteropForGoogle | [google/interop-ios-for-google-sdks](https://github.com/google/interop-ios-for-google-sdks) — Apache-2.0. | **Transitive only** for Google SDK interoperation. |
| iOSSnapshotTestCase | Commonly refers to Facebook's FBSnapshotTestCase / iOSSnapshotTestCase lineage; exact upstream and current support need verification. | **Do not add alongside swift-snapshot-testing.** Prefer one maintained SwiftPM snapshot framework and keep it test-only. |
| KeyboardToolbar | Ambiguous package name; no unique upstream identity confirmed. | **Blocked.** Native SwiftUI `toolbar(placement: .keyboard)` is preferred when it satisfies the UX. |
| leveldb | [google/leveldb](https://github.com/google/leveldb) / Firebase's fork — BSD-3-Clause. | **Transitive only** if Firebase or another selected package requires it. For local TSM evidence storage, first evaluate platform SQLite and current file/manifest model. |
| MathJax | [mathjax/MathJax](https://github.com/mathjax/MathJax) — MIT; JavaScript/HTML/MathML rendering engine. | **Build-time/offline asset generation only** if rich equations are needed. Do not embed a browser/WebView runtime in the Unreal operator product. For native iOS, prefer a native math renderer or pre-render verified equations to packaged vector/raster assets. |
| Mermaid | [mermaid-js/mermaid](https://github.com/mermaid-js/mermaid) — MIT; JavaScript diagram renderer. | **Documentation/build-time only.** Export diagrams to SVG/PNG during authoring; do not add JS/browser rendering to native simulation. Sanitize and review generated SVG assets. |
| nanopb | [nanopb/nanopb](https://github.com/nanopb/nanopb) — zlib license. Firebase also maintains a fork used in its Apple SDK graph. | **Transitive or generated-code boundary only** if protobuf-C is required. Preserve zlib notice and mark modified source. Do not add independently without schemas/size constraints. |
| Promises | [google/promises](https://github.com/google/promises) — Apache-2.0. | **Avoid direct adoption.** Prefer Swift async/await and structured concurrency for new Swift code. Retain only when required transitively by selected SDKs. |
| Runestone | [simonbs/Runestone](https://github.com/simonbs/Runestone) — MIT; iOS code editor using Tree-sitter. | **Optional iOS authoring/diagnostic feature.** Could support editing local configuration/scripts, but not necessary for the operator's core map/engineering workflows. Requires grammar/source notices and bounded file handling. |
| SDWebImage | [SDWebImage/SDWebImage](https://github.com/SDWebImage/SDWebImage) — MIT. | **Choose one image-loading/cache stack.** Kingfisher was evaluated in the prior batch; do not add both. Since TSM is online-first, use a single network image loader/cache only if a real remote image catalogue is required; preserve local asset fallback, source attribution, cache age and content validation. Native local asset loading remains the fallback. |
| seti-ui | Seti UI is an editor theme/asset collection rather than a native application dependency; exact intended upstream/package identity is not pinned. | **Do not add to runtime.** If useful for Runestone code editor styling, port only the needed theme tokens/assets and retain the exact upstream license/attribution. |
| SnapKit | [SnapKit/SnapKit](https://github.com/SnapKit/SnapKit) — MIT. | **Not needed for SwiftUI-first app.** UIKit Auto Layout DSL only; use SwiftUI layout. Add only if a concrete UIKit view needs programmatic constraints and the project already standardizes on SnapKit. |
| SQLite.swift | [stephencelis/SQLite.swift](https://github.com/stephencelis/SQLite.swift) — MIT. | **Evaluate only for a real relational local-store requirement.** Prefer SQLite through system APIs or a single chosen abstraction; do not add two database wrappers. Must test migration, corruption recovery, WAL, concurrency and encrypted-data requirements. |
| swift-argument-parser | [apple/swift-argument-parser](https://github.com/apple/swift-argument-parser) — Apache-2.0 with Swift Runtime Library Exception. | **Adopt candidate for TSMWorldPacker/CLI tooling only.** It is a build/developer tool, not an iOS runtime dependency. |
| swift-asn1 | [apple/swift-asn1](https://github.com/apple/swift-asn1) — Apache-2.0 with Swift Runtime Library Exception. | **Transitive only** when Swift Crypto or a security protocol requires it; do not add direct ASN.1 parsing without a format need. |
| cmark-gfm | [swiftlang/swift-cmark](https://github.com/swiftlang/swift-cmark) — BSD-2-Clause. | **Transitive parser** for swift-markdown. Preserve the independent cmark license. |
| swift-collections | [apple/swift-collections](https://github.com/apple/swift-collections) — Apache-2.0 with Swift Runtime Library Exception. | **Adopt selectively** where Deque/Ordered collections solve a real data-structure need. Avoid blanket imports. |
| swift-crypto | [apple/swift-crypto](https://github.com/apple/swift-crypto) — Apache-2.0 with Swift Runtime Library Exception. | **Evaluate only if CryptoKit is insufficient** on supported Apple platforms or cross-platform core code must share cryptographic primitives. For iOS, prefer CryptoKit where it meets requirements. Never implement custom crypto. |
| swift-http-types | [apple/swift-http-types](https://github.com/apple/swift-http-types) — Apache-2.0 with Swift Runtime Library Exception. | **Optional network-boundary utility.** Use only with an approved HTTP service/client abstraction. |
| swift-markdown | [swiftlang/swift-markdown](https://github.com/swiftlang/swift-markdown) — Apache-2.0 with Runtime Library Exception; depends on cmark-gfm (BSD-2-Clause). | **Adopt candidate** for local Markdown parsing/documentation display. Keep Markdown rendering native; sanitize links/images and avoid executing embedded HTML. Toolchain compatibility must be checked against the app's Swift 5.9 manifest. |
| swift-openapi-runtime | [apple/swift-openapi-runtime](https://github.com/apple/swift-openapi-runtime) — Apache-2.0 with Swift Runtime Library Exception. | **Optional only** with generated clients and a defined OpenAPI contract. |
| swift-openapi-urlsession | [apple/swift-openapi-urlsession](https://github.com/apple/swift-openapi-urlsession) — Apache-2.0 with Swift Runtime Library Exception. | **Optional transport** paired with Swift OpenAPI Generator/runtime; URLSession is otherwise enough. |
| SwiftProtobuf | [apple/swift-protobuf](https://github.com/apple/swift-protobuf) — Apache-2.0 with Swift Runtime Library Exception. | **Adopt only for a selected protobuf interchange schema** shared with server/native components. Pin protoc/plugin and runtime versions together; include generated-code notices. |
| swift-snapshot-testing | [pointfreeco/swift-snapshot-testing](https://github.com/pointfreeco/swift-snapshot-testing) — MIT. | **Test-only candidate.** Prefer this over legacy iOSSnapshotTestCase. Accessibility and interaction tests remain separate from snapshots. |
| swift-syntax | [swiftlang/swift-syntax](https://github.com/swiftlang/swift-syntax) — Apache-2.0 with Runtime Library Exception. | **Build-tool/macro dependency only.** Version must match the selected Swift compiler/toolchain. Do not link into app runtime. |
| swift-toolchain-sqlite | Apple Swift toolchain SQLite package; exact release/API/license and supported toolchain version must be verified against the selected Swift SDK. | **Blocked pending version/toolchain verification.** Do not introduce a second SQLite layer before choosing the persistence architecture. |
| SwiftTerm | [migueldeicaza/SwiftTerm](https://github.com/migueldeicaza/SwiftTerm) — MIT. | **Optional diagnostics/admin console only.** Not a normal operator UI requirement. Disable arbitrary command execution; expose only explicit, audited diagnostic commands if ever integrated. |
| tree-sitter | [tree-sitter/tree-sitter](https://github.com/tree-sitter/tree-sitter) — MIT. | **Optional editor/parser engine** when structured code/config editing is approved. Each grammar has its own independent license and version. |
| TreeSitterLanguages | No single canonical upstream identified from this package label. Could refer to grammar bundles or language-specific wrappers. | **Blocked.** Pin each grammar repository, commit, generated parser and LICENSE independently; never treat a grammar bundle as one license. |
| Valet | [square/Valet](https://github.com/square/Valet) — MIT. | **Choose one secure-storage abstraction.** Prior batch included SimpleKeychain; Apple's Security/Keychain APIs are the native baseline. Do not add Valet and SimpleKeychain together without a documented migration/feature gap. |
| WrappingHStack | [kieranb662/WrappingHStack](https://github.com/kieranb662/WrappingHStack) — MIT. | **Optional SwiftUI layout helper.** Add only if native FlowLayout cannot meet a tested chip/tag layout requirement. |
| xctest-dynamic-overlay | [pointfreeco/xctest-dynamic-overlay](https://github.com/pointfreeco/xctest-dynamic-overlay) — MIT. | **Test/developer-only candidate.** Keep in test target; do not ship test diagnostics in release builds. |

## Google/Firebase dependency-graph policy

The following are normally transitive Firebase/Google implementation details, not standalone application capabilities: Abseil, GoogleDataTransport, GoogleUtilities, gRPC, GTMSessionFetcher, InteropForGoogle, LevelDB, nanopb and Promises. If a Firebase product is selected, use the Firebase package's supported dependency graph and exact Package.resolved pins rather than manually adding these components. Capture every resolved package's LICENSE/NOTICE and binary artifact metadata.

GoogleAppMeasurement and Google Ads On-Device Conversion are binary/service SDKs and must be separately assessed under the actual Google SDK distribution terms. A generated acknowledgements list is not evidence that a binary is open source or that its use is appropriate. TSM has no current advertising-conversion requirement; do not include either in the baseline app.

Firebase App Check is useful only for a Firebase-backed service. It does not provide authorization for TSM data, validate engineering evidence, protect local offline files, or replace server-side access controls. Firebase's official Apple setup documentation lists product-specific modules; add only the module actually needed. Firebase service use is also subject to Firebase service terms.

## Recommended integration choices

1. **Acknowledgements / compliance:** make notices generation mandatory for every release. Use resolved dependency graphs, exact tags/commits, binary artifact checksums, full upstream license files, NOTICE files, generated-code notices and per-asset license records. Include SPDX SBOM output and a human-readable in-app acknowledgements view.
2. **Native iOS authoring:** Runestone + Tree-sitter only if the app gains a genuine local code/config editor. Use swift-markdown for documentation rendering. MathJax and Mermaid stay in build-time authoring, exporting static reviewed assets.
3. **Local persistence:** retain Foundation/CryptoKit and current TSMWorld package format unless a measured query/migration need justifies SQLite. Choose one SQLite wrapper, not multiple.
4. **Image handling:** keep local assets by default. If network image browsing becomes an approved feature, choose Kingfisher or SDWebImage, not both.
5. **Network APIs:** add Apollo only for GraphQL; add OpenAPI generator/runtime/URLSession only for a concrete OpenAPI service. Keep HTTP clients behind a service boundary and all core workflows functional offline.
6. **Crypto and serialization:** use CryptoKit for Apple targets; Swift Crypto only for cross-platform portability or missing primitives. Use SwiftProtobuf only when a shared schema exists. Avoid manual cryptography/ASN.1.
7. **Testing:** one snapshot framework (swift-snapshot-testing) plus XCTest/XCUITest accessibility, behavior and offline tests. Test-only packages must not enter release link graphs.
8. **Unreal:** no Swift package is linked into UE. Use Slate/UMG, Unreal's native asset and image pipeline, platform Keychain/credential facilities through narrow platform adapters, and existing native serialization/storage APIs. Any C/C++ transitive component is separately pinned and licensed.

## Required acceptance gates before any package becomes "adopted"

- Pin exact release tags and immutable commit IDs; no branch/main dependencies.
- Resolve Package.resolved and record every direct/transitive package and binary target.
- Capture upstream LICENSE, NOTICE, copyright, patent terms and bundled notices at those exact revisions.
- Generate SPDX SBOM and verify artifact SHA-256; distinguish source-built packages from vendor binary XCFrameworks.
- Run vulnerability and secret scans; review transitive binary provenance and export/privacy manifests.
- Build iOS Simulator and supported device configurations with the actual Xcode/Swift toolchain. Current app manifest is Swift tools 5.9; Swift 6.2-only releases require a planned toolchain migration, not a silent package bump.
- Run unit, integration, UI, accessibility, offline/no-network, cancellation, persistence migration/corruption, parser fuzz and performance tests applicable to the selected feature.
- Build Unreal targets only for C/C++ integrations actually selected; verify packaged notices and no regression in offline simulation.
- Do not mark a package integrated until the real target build and tests pass.

## References

- Firebase Apple SDK setup and supported products: https://firebase.google.com/docs/ios/setup
- Firebase Apple SDK Package.swift and declared dependencies: https://github.com/firebase/firebase-ios-sdk/blob/main/Package.swift
- GoogleUtilities upstream scope: https://github.com/google/GoogleUtilities
- Apollo iOS license and purpose: https://github.com/apollographql/apollo-ios
- Runestone purpose and Tree-sitter dependency: https://github.com/simonbs/Runestone
- Swift language license / Runtime Library Exception: https://www.swift.org/legal/license.html
- SwiftTerm package compatibility/activity: https://swiftpackageindex.com/migueldeicaza/SwiftTerm
- Firebase App Check Apple platform integration: https://firebase.google.com/docs/app-check/ios/app-attest-provider
