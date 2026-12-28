import Foundation
import Capacitor

/// Capacitor bridge exposing `TSMMapDataFabricService` to the web layer.
///
/// JavaScript usage (after `npx cap sync ios`):
/// ```js
/// const { TSMDataFabric } = Capacitor.Plugins;
/// const { stations, error } = await TSMDataFabric.fetchGauges();
/// // stations: [{ id, name, latitude, longitude, stageFt, gageZeroNavd88Ft,
/// //              navd88WseFt, status, provenanceSignature }]
/// // status is one of: "LIVE OBSERVATION" | "STALE" | "CANDIDATE" | "SOURCE UNAVAILABLE"
/// ```
///
/// Auto-registered at runtime via `CAPBridgedPlugin` (Capacitor 5+); no
/// Objective-C `.m` registration file is required. The class only needs to be
/// compiled into the App target's Sources build phase.
@objc(TSMDataFabricPlugin)
public class TSMDataFabricPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "TSMDataFabricPlugin"
    public let jsName = "TSMDataFabric"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "fetchGauges", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "searchTelemetry", returnType: CAPPluginReturnPromise)
    ]

    private let service = TSMMapDataFabricService()
    private let telemetrySearch = TSMTelemetrySearchClient()

    /// Executes SQL-authorized semantic telemetry search through the TSM API.
    @objc func searchTelemetry(_ call: CAPPluginCall) {
        var options: [String: Any] = [:]
        for key in ["query", "gauge_id", "since", "until", "bbox", "spatial_layer", "k", "max_candidates"] {
            if let value = call.options[key] { options[key] = value }
        }
        Task { @MainActor in
            do {
                let result = try await telemetrySearch.search(options: options)
                call.resolve(result)
            } catch {
                call.reject("Telemetry search failed: " + error.localizedDescription)
            }
        }
    }

    /// Fetches community river gauges via the native data-fabric service and
    /// resolves with the decoded stations as JSON. On network failure the
    /// service returns fail-closed offline records (status "SOURCE
    /// UNAVAILABLE") and the error is surfaced in the `error` field — the call
    /// still resolves so the web layer can render the unavailable state.
    @objc func fetchGauges(_ call: CAPPluginCall) {
        Task { @MainActor in
            await service.fetchCommunityGauges()
            let encoder = JSONEncoder()
            encoder.dateEncodingStrategy = .iso8601
            do {
                let data = try encoder.encode(service.stations)
                let json = try JSONSerialization.jsonObject(with: data)
                var result: [String: Any] = ["stations": json]
                if let errorMessage = service.lastErrorMessage {
                    result["error"] = errorMessage
                }
                call.resolve(result)
            } catch {
                call.reject("Failed to encode gauge stations: \(error.localizedDescription)")
            }
        }
    }
}


/// HTTPS-only Capacitor transport for the shared TSM telemetry search API.
/// Configure TSM_TELEMETRY_API_BASE_URL in the iOS Info.plist; no API host or
/// credentials are embedded in the application bundle.
private final class TSMTelemetrySearchClient {
    func search(options: [String: Any]) async throws -> [String: Any] {
        guard let configured = Bundle.main.object(forInfoDictionaryKey: "TSM_TELEMETRY_API_BASE_URL") as? String,
              let base = URL(string: configured),
              let scheme = base.scheme?.lowercased(),
              let host = base.host?.lowercased() else {
            throw NSError(domain: "TSMTelemetry", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "TSM_TELEMETRY_API_BASE_URL is not configured"])
        }
        let localDevelopment = scheme == "http" &&
            (host == "localhost" || host == "127.0.0.1" || host == "::1")
        guard scheme == "https" || localDevelopment,
              base.user == nil, base.password == nil, base.query == nil, base.fragment == nil,
              base.path.isEmpty || base.path == "/" else {
            throw NSError(domain: "TSMTelemetry", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "Telemetry API must use HTTPS and contain no embedded credentials"])
        }
        guard let query = options["query"] as? String,
              !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              query.count <= 2048 else {
            throw NSError(domain: "TSMTelemetry", code: 3,
                          userInfo: [NSLocalizedDescriptionKey: "Telemetry query must contain 1–2048 characters"])
        }

        var components = URLComponents(url: base, resolvingAgainstBaseURL: false)
        components?.path = "/api/v1/telemetry/search/text"
        components?.query = nil
        components?.fragment = nil
        guard let endpoint = components?.url else {
            throw NSError(domain: "TSMTelemetry", code: 4,
                          userInfo: [NSLocalizedDescriptionKey: "Telemetry API endpoint is invalid"])
        }
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = 30
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        let requestBody = try JSONSerialization.data(withJSONObject: options, options: [.sortedKeys])
        guard requestBody.count <= 1_048_576 else {
            throw NSError(domain: "TSMTelemetry", code: 6,
                          userInfo: [NSLocalizedDescriptionKey: "Telemetry search request exceeds 1 MiB"])
        }
        request.httpBody = requestBody
        request.httpShouldHandleCookies = false

        let (data, response) = try await URLSession.shared.data(for: request)
        guard data.count <= 4 * 1024 * 1024,
              let http = response as? HTTPURLResponse,
              http.statusCode == 200,
              http.url?.host?.lowercased() == host,
              http.url?.scheme?.lowercased() == scheme,
              let object = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw NSError(domain: "TSMTelemetry", code: 5,
                          userInfo: [NSLocalizedDescriptionKey: "Telemetry API returned an invalid or unsuccessful response"])
        }
        return object
    }
}
