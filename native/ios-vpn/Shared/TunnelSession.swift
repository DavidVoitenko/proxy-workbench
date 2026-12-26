// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import Network

// A small, prefiltered set also works when iOS wakes the extension without the app.
struct TunnelPlan: Codable, Equatable, Sendable {
    let id: UUID
    let servers: [ServerNode]
    let country: String?
    let allowPublic: Bool
    let protect: Bool
    static let maxBytes = 256 * 1024
    static let storageKey = "verified-tunnel-plan-v1"

    init?(own: [ServerNode], shared: [ServerNode], settings: AppSettings, excluding: Set<String> = []) {
        let eligible = FailoverEngine.candidates(ownServers: own, publicServers: shared,
                                                settings: settings, excluding: excluding)
        guard !eligible.isEmpty else { return nil }
        id = UUID()
        servers = Array(eligible.prefix(12))
        country = settings.selectedCountryCode
        allowPublic = settings.allowPublicServers
        protect = settings.killSwitchEnabled
    }

    var settings: AppSettings {
        AppSettings(selectedCountryCode: country, allowPublicServers: allowPublic, killSwitchEnabled: protect)
    }

    func save(to store: any SecureKeyValueStore) throws {
        let data = try JSONEncoder().encode(self)
        guard data.count <= Self.maxBytes else { throw CoreError.invalidConfig("too_large") }
        try store.write(key: Self.storageKey, data: data)
    }

    static func load(from store: any SecureKeyValueStore) -> Self? {
        guard let data = store.read(key: storageKey), data.count <= maxBytes,
              let plan = try? JSONDecoder().decode(Self.self, from: data),
              (1...12).contains(plan.servers.count),
              plan.servers.allSatisfy({ (1...65535).contains($0.port) && !$0.host.isEmpty &&
                  (plan.allowPublic || !$0.origin.isStranger) }) else { return nil }
        return plan
    }
}

// Only a matching live extension may confirm the current request.
struct TunnelReport: Codable {
    let planID: UUID
    let serverID: String
    let country: String?
    let ip: String
    let trusted: Bool
    let since: Date
    let received: UInt64
    let sent: UInt64

    init(plan: TunnelPlan, session: ActiveSession) {
        planID = plan.id
        serverID = session.server.id
        country = session.verifiedExitCountry
        ip = session.verifiedExitIP
        trusted = session.certificatesVerified
        since = session.connectedAt
        received = session.traffic.rxBytes
        sent = session.traffic.txBytes
    }

    func session(in plan: TunnelPlan) -> ActiveSession? {
        guard plan.id == planID, trusted, ExitTrace.validIP(ip),
              plan.country == nil || country == plan.country,
              let server = plan.servers.first(where: { $0.id == serverID }) else { return nil }
        return ActiveSession(server: server, verifiedExitCountry: country, verifiedExitIP: ip,
                             certificatesVerified: true, connectedAt: since,
                             traffic: TrafficSnapshot(rxBytes: received, txBytes: sent))
    }
}

enum ExitTrace {
    static func validIP(_ value: String) -> Bool {
        IPv4Address(value) != nil || IPv6Address(value) != nil
    }

    // Same HTTPS trace format as Android. Neither IP nor country comes from a link label.
    static func parse(_ body: Data, expectedCountry: String?, throughProxy: Bool) -> ExitVerification {
        let invalid = ExitVerification(ok: false, errorCode: "invalid_exit")
        guard throughProxy, body.count <= 4096, let text = String(data: body, encoding: .utf8) else { return invalid }
        var ip: String?
        var country: String?
        for line in text.split(whereSeparator: { $0.isNewline }) {
            if line.hasPrefix("ip=") {
                guard ip == nil else { return invalid }
                ip = String(line.dropFirst(3))
            } else if line.hasPrefix("loc=") {
                guard country == nil else { return invalid }
                country = String(line.dropFirst(4))
            }
        }
        guard let ip, validIP(ip), let country, country.utf8.count == 2,
              country.utf8.allSatisfy({ (65...90).contains($0) }) else { return invalid }
        let matches = expectedCountry == nil || expectedCountry?.uppercased() == country
        return ExitVerification(ok: matches, exitIP: ip, countryCode: country,
                                matchesExpectedCountry: matches, changedFromDirectIP: throughProxy,
                                errorCode: matches ? nil : "country_mismatch")
    }
}
