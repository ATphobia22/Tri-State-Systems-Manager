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
    func testResponseDecoderAcceptsFractionalUtcTimestampsAndPreservesGageDatum() throws {
        let client = try TSMTelemetrySearchClient(baseURL: URL(string: "https://api.example.test")!)
        let hash = String(repeating: "a", count: 64)
        let json = """
        {
          "results": [{
            "score": 0.91,
            "vector_id": "1001",
            "site_no": "03378500",
            "parameter_code": "00065",
            "time": "2026-12-25T12:00:00.123456Z",
            "value_ft": 12.7,
            "value_raw": 12.7,
            "vertical_datum": "GAGE_DATUM",
            "quality_status": "PROVISIONAL",
            "datum_gate_status": "VERIFIED_NAVD88_STATION_REFERENCE",
            "datum_snapshot_sha256": "\(hash)",
            "source_content_sha256": "\(hash)",
            "source_uri": "https://api.waterdata.usgs.gov/ogcapi/v1/collections/latest-continuous/items",
            "nwps_observed_category": "minor",
            "nwps_forecast_category": "moderate",
            "nwps_flood_categories": {"action": {"stage": 12.0, "flow": 2.0}},
            "nwps_stage_units": "ft",
            "nwps_flow_units": "kcfs",
            "nwps_content_sha256": null,
            "nwps_source_uri": null,
            "nwps_retrieved_at": null
          }],
          "candidate_count": 1,
          "returned_count": 1,
          "index": "turbovec-idmap",
          "calibration_state": "uncalibrated",
          "filtering": "postgresql-postgis-allowlist-before-vector-search"
        }
        """
        let response = try client.decodeResponse(Data(json.utf8))
        XCTAssertEqual(response.results.count, 1)
        XCTAssertEqual(response.results[0].verticalDatum, "GAGE_DATUM")
        XCTAssertEqual(response.results[0].nwpsObservedCategory, "minor")
        XCTAssertEqual(response.results[0].nwpsFloodCategories?["action"]?.stage, 12.0)
        XCTAssertEqual(
            response.results[0].time.timeIntervalSince1970.truncatingRemainder(dividingBy: 1),
            0.123456,
            accuracy: 0.001
        )
    }

}


    func testRejectsTimezoneNaiveTelemetryTimeFilters() {
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(
            query: "gage height",
            since: "2026-12-25T12:00:00"
        ))
    }

    func testRejectsReversedTelemetryTimeFilters() {
        XCTAssertThrowsError(try TSMTelemetrySearchRequest(
            query: "gage height",
            since: "2026-12-25T13:00:00Z",
            until: "2026-12-25T12:00:00Z"
        ))
    }
