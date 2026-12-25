import XCTest
@testable import TSMEngineeringCore

final class TelemetrySearchClientTests: XCTestCase {
    func testRequestUsesSharedTextSearchEndpointAndSnakeCaseContract() throws {
        let client = try TSMTelemetrySearchClient(baseURL: URL(string: "https://api.example.test")!)
        let search = try TSMTelemetrySearchRequest(
            query: "  stage near floodway  ",
            gaugeID: "03378500",
            bbox: [-88, 37, -87, 39],
            spatialLayer: "idnr_floodways",
            k: 12
        )
        let request = try client.makeRequest(search)
        XCTAssertEqual(request.url?.absoluteString, "https://api.example.test/api/v1/telemetry/search/text")
        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Content-Type"), "application/json")
        let object = try XCTUnwrap(
            JSONSerialization.jsonObject(with: XCTUnwrap(request.httpBody)) as? [String: Any]
        )
        XCTAssertEqual(object["query"] as? String, "stage near floodway")
        XCTAssertEqual(object["gauge_id"] as? String, "03378500")
        XCTAssertEqual(object["spatial_layer"] as? String, "idnr_floodways")
    }

    func testSearchRequestRejectsInvalidFiltersAndBounds() {
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(query: " "))
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(query: "stage", gaugeID: "bad"))
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(query: "stage", bbox: [1, 2, 0, 3]))
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(query: "stage", spatialLayer: "untrusted_table"))
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(query: "stage", k: 101))
    }

    func testClientRequiresHttpsOutsideLocalDevelopment() {
        XCTAssertThrowsError(
            try TSMTelemetrySearchClient(baseURL: URL(string: "http://api.example.test")!)
        )
        XCTAssertNoThrow(
            try TSMTelemetrySearchClient(baseURL: URL(string: "http://127.0.0.1:8086")!)
        )
        XCTAssertThrowsError(
            try TSMTelemetrySearchClient(baseURL: URL(string: "https://user:pass@api.example.test")!)
        )
    }
}
