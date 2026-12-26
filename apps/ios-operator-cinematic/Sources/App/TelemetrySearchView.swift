import SwiftUI

struct TelemetrySearchView: View {
    @AppStorage("TSM_TELEMETRY_API_BASE_URL") private var apiBaseURL: String
    @State private var query = ""
    @State private var gaugeID = ""
    @State private var since = ""
    @State private var until = ""
    @State private var bboxText = ""
    @State private var spatialLayer = ""
    @State private var response: TSMTelemetrySearchResponse?
    @State private var errorMessage: String?
    @State private var isSearching = false

    init() {
        let configured = Bundle.main.object(forInfoDictionaryKey: "TSM_TELEMETRY_API_BASE_URL") as? String ?? ""
        _apiBaseURL = AppStorage(wrappedValue: configured, "TSM_TELEMETRY_API_BASE_URL")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("TURBOVEC / VERIFIED TELEMETRY SEARCH")
                .font(.system(size: 11, weight: .heavy, design: .monospaced))
                .foregroundStyle(Color.cyan)
            Text("PostgreSQL/PostGIS applies station, time, quality, datum, and polygon filters before the semantic index ranks candidates.")
                .font(.system(size: 12))
                .foregroundStyle(.white.opacity(0.72))

            Group {
                TextField("Private BFF origin (HTTPS)", text: $apiBaseURL)
                    .textInputAutocapitalization(.never)
                    .keyboardType(.URL)
                    .autocorrectionDisabled()
                TextField("Search observations or flood categories", text: $query)
                    .textInputAutocapitalization(.sentences)
                TextField("USGS station ID (optional)", text: $gaugeID)
                    .keyboardType(.numberPad)
                TextField("Since ISO-8601 with timezone (optional)", text: $since)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                TextField("Until ISO-8601 with timezone (optional)", text: $until)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                TextField("WGS84 bbox west,south,east,north (optional)", text: $bboxText)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                Picker("PostGIS layer", selection: $spatialLayer) {
                    Text("No polygon filter").tag("")
                    Text("IDNR floodways").tag("idnr_floodways")
                    Text("Parcels").tag("parcels")
                }
                .tint(.cyan)
            }
            .font(.system(size: 12))
            .padding(11)
            .background(Color.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 10))

            Button {
                Task { await runSearch() }
            } label: {
                HStack {
                    Image(systemName: "magnifyingglass")
                    Text(isSearching ? "SEARCHING…" : "SEARCH VERIFIED TELEMETRY")
                    Spacer()
                    if isSearching { ProgressView().tint(.black) }
                }
                .font(.system(size: 11, weight: .heavy, design: .monospaced))
                .foregroundStyle(.black)
                .padding(13)
                .background(Color.cyan, in: RoundedRectangle(cornerRadius: 10))
            }
            .disabled(isSearching || query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)

            if let errorMessage {
                Text(errorMessage)
                    .font(.system(size: 11))
                    .foregroundStyle(.orange)
                    .accessibilityAddTraits(.isStaticText)
            }

            if let response {
                VStack(alignment: .leading, spacing: 6) {
                    Text("\(response.returnedCount) results / \(response.candidateCount) SQL-authorized candidates")
                        .font(.system(size: 11, weight: .bold, design: .monospaced))
                        .foregroundStyle(Color.cyan)
                    Text("Index: \(response.index) • Calibration: \(response.calibrationState)")
                        .font(.system(size: 10, design: .monospaced))
                        .foregroundStyle(.white.opacity(0.65))
                    ForEach(response.results, id: \.vectorId) { item in
                        resultCard(item)
                    }
                }
            }
        }
        .padding(16)
        .background(Color(red: 0.045, green: 0.074, blue: 0.12).opacity(0.95),
                    in: RoundedRectangle(cornerRadius: 18))
        .overlay(RoundedRectangle(cornerRadius: 18).stroke(Color.cyan.opacity(0.22)))
    }

    @ViewBuilder
    private func resultCard(_ item: TSMTelemetrySearchResult) -> some View {
        let isStage = item.parameterCode == "00065"
        let value = isStage ? item.valueFt : item.valueRaw
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text("\(item.siteNo) • \(isStage ? "GAGE HEIGHT" : "DISCHARGE")")
                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                    .foregroundStyle(Color.cyan)
                Spacer()
                Text(String(format: "%.4f", item.score))
                    .font(.system(size: 10, design: .monospaced))
                    .foregroundStyle(.white.opacity(0.65))
            }
            Text(value.map { String(format: "%.2f %@", $0, isStage ? "ft · GAGE_DATUM" : "cfs") } ?? "Unavailable")
                .font(.system(size: 17, weight: .bold, design: .monospaced))
                .foregroundStyle(.white)
            Text(item.time.formatted(date: .numeric, time: .standard))
                .font(.system(size: 10, design: .monospaced))
                .foregroundStyle(.white.opacity(0.65))
            Text("\(item.qualityStatus) (code \(item.qualityCode)) • \(item.datumGateStatus)")
                .font(.system(size: 10, design: .monospaced))
                .foregroundStyle(.white.opacity(0.72))
            Text("NOAA observed \(item.nwpsObservedCategory ?? "unavailable") • forecast \(item.nwpsForecastCategory ?? "unavailable")")
                .font(.system(size: 10))
                .foregroundStyle(.white.opacity(0.72))
            if let url = URL(string: item.sourceUri) {
                Link("OPEN USGS SOURCE", destination: url)
                    .font(.system(size: 10, weight: .bold, design: .monospaced))
                    .foregroundStyle(Color.cyan)
            }
        }
        .padding(11)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.black.opacity(0.25), in: RoundedRectangle(cornerRadius: 10))
    }

    @MainActor
    private func runSearch() async {
        isSearching = true
        errorMessage = nil
        response = nil
        defer { isSearching = false }
        do {
            guard let baseURL = URL(string: apiBaseURL.trimmingCharacters(in: .whitespacesAndNewlines)) else {
                throw TSMTelemetrySearchError.invalidBaseURL
            }
            let normalizedGauge = gaugeID.trimmingCharacters(in: .whitespacesAndNewlines)
            let request = try TSMTelemetrySearchRequest(
                query: query,
                gaugeID: normalizedGauge.isEmpty ? nil : normalizedGauge,
                since: since.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : since.trimmingCharacters(in: .whitespacesAndNewlines),
                until: until.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : until.trimmingCharacters(in: .whitespacesAndNewlines),
                bbox: try parseBoundingBox(),
                spatialLayer: spatialLayer.isEmpty ? nil : spatialLayer
            )
            let client = try TSMTelemetrySearchClient(baseURL: baseURL)
            response = try await client.search(request)
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func parseBoundingBox() throws -> [Double]? {
        let value = bboxText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return nil }
        let parts = value.split(separator: ",").compactMap {
            Double($0.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        guard parts.count == 4 else { throw TSMTelemetrySearchError.invalidBoundingBox }
        return parts
    }
}
