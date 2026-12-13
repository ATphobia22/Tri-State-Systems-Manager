import Foundation

/// Canonical USGS station identity registry for live and cached observations.
/// Station identifiers are validated against source metadata; names are not inferred
/// from nearby geography or reused across different river systems.
public struct USGSStation: Equatable, Sendable {
    public let id: String
    public let name: String

    public init(id: String, name: String) {
        self.id = id
        self.name = name
    }
}

public enum USGSStationRegistry {
    public static let wabash: [USGSStation] = [
        USGSStation(id: "03378500", name: "Wabash River at New Harmony, IN"),
        USGSStation(id: "03377500", name: "Wabash River at Mount Carmel, IL")
    ]

    public static let ohio: [USGSStation] = [
        USGSStation(id: "03322000", name: "Ohio River at Evansville, IN")
    ]

    public static let all: [USGSStation] = wabash + ohio

    public static func station(id: String) -> USGSStation? {
        all.first(where: { $0.id == id })
    }
}
