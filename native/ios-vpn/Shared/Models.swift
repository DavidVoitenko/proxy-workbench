// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

public enum ServerProtocol: String, Codable, CaseIterable, Sendable {
    case vless
    case vmess
    case trojan
    case shadowsocks
    case socks5
    case http
}

public enum ServerOrigin: String, Codable, Sendable {
    case own
    case subscription
    case publicList

    public var isStranger: Bool {
        self == .publicList
    }
}

public enum SpeedTier: String, Codable, Sendable {
    case fast
    case normal
    case slow
    case unknown

    public var signalBars: Int {
        switch self {
        case .fast: return 4
        case .normal: return 3
        case .slow: return 1
        case .unknown: return 0
        }
    }

    public static func from(delayMs: Int?) -> SpeedTier {
        guard let delayMs, delayMs > 0 else { return .unknown }
        if delayMs < 250 { return .fast }
        if delayMs < 700 { return .normal }
        return .slow
    }
}

public enum ThemeChoice: String, Codable, CaseIterable, Identifiable, Sendable {
    case dark
    case light
    case system

    public var id: String { rawValue }
}

public enum WorldRegion: String, CaseIterable, Identifiable, Sendable {
    case europe
    case asia
    case america
    case oceania
    case africa

    public var id: String { rawValue }

    public var localizationKey: String {
        "face_region_\(rawValue)"
    }

    public static func region(for countryCode: String) -> WorldRegion {
        let code = countryCode.uppercased()
        if europeCodes.contains(code) { return .europe }
        if asiaCodes.contains(code) { return .asia }
        if americaCodes.contains(code) { return .america }
        if oceaniaCodes.contains(code) { return .oceania }
        return .africa
    }

    private static let europeCodes: Set<String> = [
        "AL", "AD", "AT", "BE", "BA", "BG", "BY", "CH", "CY", "CZ", "DE", "DK",
        "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU", "IE", "IS", "IT", "LI",
        "LT", "LU", "LV", "MC", "MD", "ME", "MK", "MT", "NL", "NO", "PL", "PT",
        "RO", "RS", "RU", "SE", "SI", "SK", "SM", "UA", "VA",
    ]
    private static let asiaCodes: Set<String> = [
        "AE", "AF", "AM", "AZ", "BD", "BH", "BN", "BT", "CN", "GE", "HK", "ID",
        "IL", "IN", "IQ", "IR", "JO", "JP", "KG", "KH", "KR", "KW", "KZ", "LA",
        "LB", "LK", "MM", "MN", "MO", "MV", "MY", "NP", "OM", "PH", "PK", "QA",
        "SA", "SG", "SY", "TH", "TJ", "TM", "TR", "TW", "UZ", "VN", "YE",
    ]
    private static let americaCodes: Set<String> = [
        "AR", "BB", "BO", "BR", "BS", "BZ", "CA", "CL", "CO", "CR", "CU", "DO",
        "EC", "GT", "GY", "HN", "HT", "JM", "MX", "NI", "PA", "PE", "PR", "PY",
        "SR", "SV", "TT", "US", "UY", "VE",
    ]
    private static let oceaniaCodes: Set<String> = [
        "AU", "FJ", "GU", "NZ", "PG", "WS",
    ]
}

public enum CountrySortOrder: String, CaseIterable, Identifiable, Sendable {
    case speed
    case name
    case many
    case region

    public var id: String { rawValue }

    public var localizationKey: String {
        switch self {
        case .speed: return "face_order_speed"
        case .name: return "face_order_name"
        case .many: return "face_order_many"
        case .region: return "face_order_region"
        }
    }
}

public struct ServerNode: Identifiable, Codable, Equatable, Hashable, Sendable {
    public let id: String
    public let proto: ServerProtocol
    public let title: String
    public let host: String
    public let port: Int
    public let countryCode: String?
    public let delayMs: Int?
    public let kbps: Int?
    public let origin: ServerOrigin
    public let rawLink: String
    public let options: [String: String]

    public init(
        id: String? = nil,
        proto: ServerProtocol,
        title: String,
        host: String,
        port: Int,
        countryCode: String? = nil,
        delayMs: Int? = nil,
        kbps: Int? = nil,
        origin: ServerOrigin = .own,
        rawLink: String = "",
        options: [String: String] = [:]
    ) {
        self.proto = proto
        self.title = title
        self.host = host
        self.port = port
        self.countryCode = countryCode?.uppercased()
        self.delayMs = delayMs
        self.kbps = kbps
        self.origin = origin
        self.rawLink = rawLink
        self.options = options
        if let id, !id.isEmpty {
            self.id = id
        } else {
            let credential = options["uuid"] ?? options["password"] ?? options["username"] ?? ""
            let sni = options["sni"] ?? ""
            self.id = Self.canonicalID(proto: proto, host: host, port: port, credential: credential, sni: sni)
        }
    }

    public static func canonicalID(
        proto: ServerProtocol,
        host: String,
        port: Int,
        credential: String,
        sni: String
    ) -> String {
        let base = "\(proto.rawValue)|\(host.lowercased())|\(port)|\(credential)|\(sni.lowercased())"
        var hash: UInt64 = 14695981039346656037
        for byte in base.utf8 {
            hash ^= UInt64(byte)
            hash &*= 1099511628211
        }
        return String(format: "%016llx", hash)
    }

    public var placeKey: String {
        "\(host.lowercased()):\(port)"
    }

    public var speedTier: SpeedTier {
        SpeedTier.from(delayMs: delayMs)
    }
}

public struct SubscriptionEntry: Identifiable, Codable, Equatable, Sendable {
    public let id: String
    public let url: String
    public let title: String
    public var lastUpdated: Date?
    public var serverCount: Int

    public init(id: String = UUID().uuidString, url: String, title: String? = nil, lastUpdated: Date? = nil, serverCount: Int = 0) {
        self.id = id
        self.url = url
        self.title = title ?? (URL(string: url)?.host ?? url)
        self.lastUpdated = lastUpdated
        self.serverCount = serverCount
    }
}

public struct CountrySummary: Identifiable, Codable, Equatable, Sendable {
    public var id: String { code }
    public let code: String
    public let workingCount: Int
    public let listedCount: Int
    public let medianMs: Int
    public let medianKbps: Int?
    public let medianLifeHours: Int?

    public init(
        code: String,
        workingCount: Int,
        listedCount: Int,
        medianMs: Int,
        medianKbps: Int? = nil,
        medianLifeHours: Int? = nil
    ) {
        self.code = code.uppercased()
        self.workingCount = max(0, workingCount)
        self.listedCount = max(0, listedCount)
        self.medianMs = max(0, medianMs)
        self.medianKbps = medianKbps
        self.medianLifeHours = medianLifeHours
    }

    public var region: WorldRegion {
        WorldRegion.region(for: code)
    }

    public var speedTier: SpeedTier {
        SpeedTier.from(delayMs: medianMs)
    }
}

public struct AppSettings: Codable, Equatable, Sendable {
    public static let currentSchemaVersion = 1

    public var schemaVersion: Int
    public var selectedCountryCode: String?
    public var pinnedServerID: String?
    public var allowPublicServers: Bool
    public var alwaysOnDemand: Bool
    public var killSwitchEnabled: Bool
    public var allowPlaintextOnStrangers: Bool
    public var theme: ThemeChoice
    public var bannedServerIDs: Set<String>
    public var bannedPlaces: Set<String>

    public init(
        schemaVersion: Int = Self.currentSchemaVersion,
        selectedCountryCode: String? = nil,
        pinnedServerID: String? = nil,
        allowPublicServers: Bool = false,
        alwaysOnDemand: Bool = false,
        killSwitchEnabled: Bool = false,
        allowPlaintextOnStrangers: Bool = false,
        theme: ThemeChoice = .dark,
        bannedServerIDs: Set<String> = [],
        bannedPlaces: Set<String> = []
    ) {
        self.schemaVersion = schemaVersion
        self.selectedCountryCode = selectedCountryCode?.uppercased()
        self.pinnedServerID = pinnedServerID
        self.allowPublicServers = allowPublicServers
        self.alwaysOnDemand = alwaysOnDemand
        self.killSwitchEnabled = killSwitchEnabled
        self.allowPlaintextOnStrangers = allowPlaintextOnStrangers
        self.theme = theme
        self.bannedServerIDs = bannedServerIDs
        self.bannedPlaces = bannedPlaces
    }

    enum CodingKeys: String, CodingKey {
        case schemaVersion
        case selectedCountryCode
        case pinnedServerID
        case allowPublicServers
        case alwaysOnDemand
        case killSwitchEnabled
        case allowPlaintextOnStrangers
        case theme
        case bannedServerIDs
        case bannedPlaces
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.schemaVersion = try c.decodeIfPresent(Int.self, forKey: .schemaVersion) ?? 1
        self.selectedCountryCode = try c.decodeIfPresent(String.self, forKey: .selectedCountryCode)?.uppercased()
        self.pinnedServerID = try c.decodeIfPresent(String.self, forKey: .pinnedServerID)
        // New options always default to off / safe baseline when reading older settings JSON.
        self.allowPublicServers = try c.decodeIfPresent(Bool.self, forKey: .allowPublicServers) ?? false
        self.alwaysOnDemand = try c.decodeIfPresent(Bool.self, forKey: .alwaysOnDemand) ?? false
        self.killSwitchEnabled = try c.decodeIfPresent(Bool.self, forKey: .killSwitchEnabled) ?? false
        self.allowPlaintextOnStrangers = try c.decodeIfPresent(Bool.self, forKey: .allowPlaintextOnStrangers) ?? false
        self.theme = try c.decodeIfPresent(ThemeChoice.self, forKey: .theme) ?? .dark
        self.bannedServerIDs = try c.decodeIfPresent(Set<String>.self, forKey: .bannedServerIDs) ?? []
        self.bannedPlaces = try c.decodeIfPresent(Set<String>.self, forKey: .bannedPlaces) ?? []
    }

    public static let `default` = AppSettings()
}

public struct TrafficSnapshot: Equatable, Sendable {
    public let rxBytes: UInt64
    public let txBytes: UInt64
    public let rxBps: Double
    public let txBps: Double
    public let samples: [Double]

    public init(rxBytes: UInt64 = 0, txBytes: UInt64 = 0, rxBps: Double = 0, txBps: Double = 0, samples: [Double] = []) {
        self.rxBytes = rxBytes
        self.txBytes = txBytes
        self.rxBps = rxBps
        self.txBps = txBps
        self.samples = samples
    }

    public var totalBytes: UInt64 { rxBytes + txBytes }
    public var downloadMbps: Double { rxBps * 8.0 / 1_000_000.0 }
    public var uploadMbps: Double { txBps * 8.0 / 1_000_000.0 }
}

public struct ActiveSession: Equatable, Sendable {
    public let server: ServerNode
    public let verifiedExitCountry: String?
    public let verifiedExitIP: String
    public let certificatesVerified: Bool
    public let connectedAt: Date
    public var traffic: TrafficSnapshot

    public init(
        server: ServerNode,
        verifiedExitCountry: String?,
        verifiedExitIP: String,
        certificatesVerified: Bool,
        connectedAt: Date = Date(),
        traffic: TrafficSnapshot = TrafficSnapshot()
    ) {
        self.server = server
        self.verifiedExitCountry = verifiedExitCountry?.uppercased()
        self.verifiedExitIP = verifiedExitIP
        self.certificatesVerified = certificatesVerified
        self.connectedAt = connectedAt
        self.traffic = traffic
    }
}

public enum ConnectionState: Equatable, Sendable {
    case disconnected
    case findingServer(checked: Int, total: Int)
    case verifyingExit(server: ServerNode)
    case connected(ActiveSession)
    case reconnecting(reason: String)
    case paused(until: Date)
    case failed(reason: String)

    public var isConnected: Bool {
        if case .connected = self { return true }
        return false
    }

    public var isBusy: Bool {
        switch self {
        case .findingServer, .verifyingExit, .reconnecting:
            return true
        default:
            return false
        }
    }

    public var activeServer: ServerNode? {
        switch self {
        case .connected(let session):
            return session.server
        case .verifyingExit(let server):
            return server
        default:
            return nil
        }
    }
}
