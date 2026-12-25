import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public struct TSMTelemetryFloodThreshold: Codable, Sendable {
    public let stage: Double?
    public let flow: Double?
}

public struct TSMTelemetrySearchResult: Decodable, Sendable {
    public let score: Double
    public let vectorId: String
    public let siteNo: String
    public let parameterCode: String
    public let time: Date
    public let valueFt: Double?
    public let valueRaw: Double
    public let verticalDatum: String?
    public let qualityStatus: String
    public let qualityCode: Int
    public let datumGateStatus: String
    public let datumSnapshotSha256: String
    public let sourceContentSha256: String
    public let sourceUri: String
    public let nwpsObservedCategory: String?
    public let nwpsForecastCategory: String?
    public let nwpsFloodCategories: [String: TSMTelemetryFloodThreshold]?
    public let nwpsStageUnits: String?
    public let nwpsFlowUnits: String?
    public let nwpsContentSha256: String?
    public let nwpsSourceUri: String?
    public let nwpsRetrievedAt: Date?
}

public struct TSMTelemetrySearchResponse: Decodable, Sendable {
    public let results: [TSMTelemetrySearchResult]
    public let candidateCount: Int
    public let returnedCount: Int
    public let index: String
    public let calibrationState: String
    public let filtering: String
}

public struct TSMTelemetrySearchRequest: Encodable, Sendable {
    public let query: String
    public let gaugeID: String?
    public let since: String?
    public let until: String?
    public let bbox: [Double]?
    public let spatialLayer: String?
    public let k: Int
    public let maxCandidates: Int

    private static func parseTimezoneAwareTimestamp(_ value: String) -> Date? {
        guard NSRegularExpression.matches(pattern: "(Z|[+-][0-9]{2}:[0-9]{2})$", in: value) else {
            return nil
        }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = formatter.date(from: value) { return date }
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.date(from: value)
    }

    public init(
        query: String,
        gaugeID: String? = nil,
        since: String? = nil,
        until: String? = nil,
        bbox: [Double]? = nil,
        spatialLayer: String? = nil,
        k: Int = 32,
        maxCandidates: Int = 50_000
    ) throws {
        let normalizedQuery = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !normalizedQuery.isEmpty, normalizedQuery.count <= 2048 else {
            throw TSMTelemetrySearchError.invalidQuery
        }
        if let gaugeID, !NSRegularExpression.matches(pattern: "^[0-9]{8}$", in: gaugeID) {
            throw TSMTelemetrySearchError.invalidGaugeIdentifier
        }
        let sinceDate = since.flatMap(Self.parseTimezoneAwareTimestamp)
        let untilDate = until.flatMap(Self.parseTimezoneAwareTimestamp)
        if (since != nil && sinceDate == nil) || (until != nil && untilDate == nil) {
            throw TSMTelemetrySearchError.invalidTimeRange
        }
        if let sinceDate, let untilDate, sinceDate > untilDate {
            throw TSMTelemetrySearchError.invalidTimeRange
        }
        if let bbox {
            guard bbox.count == 4,
                  bbox.allSatisfy(\.isFinite),
                  bbox[0] >= -180, bbox[2] <= 180, bbox[0] < bbox[2],
                  bbox[1] >= -90, bbox[3] <= 90, bbox[1] < bbox[3] else {
                throw TSMTelemetrySearchError.invalidBoundingBox
            }
        }
        if let spatialLayer, !["idnr_floodways", "parcels"].contains(spatialLayer) {
            throw TSMTelemetrySearchError.invalidSpatialLayer
        }
        guard (1...100).contains(k), (1...50_000).contains(maxCandidates) else {
            throw TSMTelemetrySearchError.invalidSearchLimits
        }
        self.query = normalizedQuery
        self.gaugeID = gaugeID
        self.since = since
        self.until = until
        self.bbox = bbox
        self.spatialLayer = spatialLayer
        self.k = k
        self.maxCandidates = maxCandidates
    }

    enum CodingKeys: String, CodingKey {
        case query, since, until, bbox, k
        case gaugeID = "gauge_id"
        case spatialLayer = "spatial_layer"
        case maxCandidates = "max_candidates"
    }
}

public enum TSMTelemetrySearchError: Error, Equatable {
    case invalidBaseURL
    case invalidQuery
    case invalidGaugeIdentifier
    case invalidBoundingBox
    case invalidTimeRange
    case invalidSpatialLayer
    case invalidSearchLimits
    case invalidResponse
    case httpStatus(Int, String)
}

public struct TSMTelemetrySearchClient {
    private let baseURL: URL
    private let session: URLSession

    public init(baseURL: URL, session: URLSession = .shared) throws {
        guard let scheme = baseURL.scheme?.lowercased(),
              let host = baseURL.host?.lowercased() else {
            throw TSMTelemetrySearchError.invalidBaseURL
        }
        let localDevelopment = scheme == "http" &&
            ["localhost", "127.0.0.1", "::1"].contains(host)
        guard scheme == "https" || localDevelopment,
              baseURL.user == nil, baseURL.password == nil,
              baseURL.query == nil, baseURL.fragment == nil,
              baseURL.path.isEmpty || baseURL.path == "/" else {
            throw TSMTelemetrySearchError.invalidBaseURL
        }
        self.baseURL = baseURL
        self.session = session
    }

    func makeRequest(_ search: TSMTelemetrySearchRequest) throws -> URLRequest {
        guard var components = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else {
            throw TSMTelemetrySearchError.invalidBaseURL
        }
        components.path = "/api/v1/telemetry/search/text"
        components.query = nil
        components.fragment = nil
        guard let endpoint = components.url else {
            throw TSMTelemetrySearchError.invalidBaseURL
        }
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = 30
        request.httpShouldHandleCookies = false
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(search)
        return request
    }

    public func search(_ search: TSMTelemetrySearchRequest) async throws -> TSMTelemetrySearchResponse {
        let request = try makeRequest(search)
        let (data, response) = try await session.data(for: request)
        guard data.count <= 4 * 1024 * 1024,
              let http = response as? HTTPURLResponse,
              http.url?.host?.lowercased() == baseURL.host?.lowercased(),
              http.url?.port == baseURL.port,
              http.url?.scheme?.lowercased() == baseURL.scheme?.lowercased() else {
            throw TSMTelemetrySearchError.invalidResponse
        }
        guard http.statusCode == 200 else {
            let body = String(data: data.prefix(2048), encoding: .utf8) ?? "non-text error response"
            throw TSMTelemetrySearchError.httpStatus(http.statusCode, body)
        }
        return try decodeResponse(data)
    }

    func decodeResponse(_ data: Data) throws -> TSMTelemetrySearchResponse {
        do {
            let decoder = JSONDecoder()
            decoder.keyDecodingStrategy = .convertFromSnakeCase
            decoder.dateDecodingStrategy = .custom { decoder in
                let container = try decoder.singleValueContainer()
                let raw = try container.decode(String.self)
                let formatter = ISO8601DateFormatter()
                formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
                if let date = formatter.date(from: raw) {
                    return date
                }
                formatter.formatOptions = [.withInternetDateTime]
                if let date = formatter.date(from: raw) {
                    return date
                }
                throw DecodingError.dataCorruptedError(
                    in: container,
                    debugDescription: "Expected an ISO-8601 timestamp with an explicit timezone"
                )
            }
            return try decoder.decode(TSMTelemetrySearchResponse.self, from: data)
        } catch {
            throw TSMTelemetrySearchError.invalidResponse
        }
    }
}

private extension NSRegularExpression {
    static func matches(pattern: String, in value: String) -> Bool {
        guard let expression = try? NSRegularExpression(pattern: pattern) else { return false }
        let range = NSRange(value.startIndex..<value.endIndex, in: value)
        return expression.firstMatch(in: value, range: range) != nil
    }
}
