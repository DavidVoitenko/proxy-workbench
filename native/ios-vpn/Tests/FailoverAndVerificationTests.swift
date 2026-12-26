// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import XCTest
@testable import WorkbenchVPN

final class FailoverAndVerificationTests: XCTestCase {
    func testExitVerificationMustPassAndForgedCertBansAndFailsOver() async {
        let core = StubCore()
        let vpn = StubVPNManagerController()
        let manager = ConnectionManager(core: core, vpnController: vpn)

        let badCert = ServerNode(id: "bad-cert", proto: .trojan, title: "BadCert", host: "bad.example.org", port: 443, countryCode: "DE", delayMs: 50, origin: .publicList)
        let wrongCountry = ServerNode(id: "wrong-cc", proto: .trojan, title: "WrongCC", host: "wrong.example.org", port: 443, countryCode: "DE", delayMs: 80, origin: .publicList)
        let good = ServerNode(id: "good", proto: .trojan, title: "Good", host: "good.example.org", port: 443, countryCode: "DE", delayMs: 120, origin: .publicList)

        await core.setBehavior(StubBehavior(certResult: CertificateCheckResult(verdict: .forged, forgedHost: "wikipedia.org")), for: badCert.id)
        await core.setBehavior(StubBehavior(exitResult: ExitVerification(ok: true, exitIP: "203.0.113.5", countryCode: "FR", matchesExpectedCountry: false, changedFromDirectIP: true)), for: wrongCountry.id)

        var settings = AppSettings(selectedCountryCode: "DE", allowPublicServers: true)
        let event = await manager.connect(ownServers: [], publicServers: [badCert, wrongCountry, good], settings: &settings)

        guard case .connected(let session) = event.state else {
            return XCTFail("Expected connected via good server, got \(event.state)")
        }
        XCTAssertEqual(session.server.id, "good")
        XCTAssertEqual(session.verifiedExitCountry, "DE")
        XCTAssertTrue(session.certificatesVerified)
        XCTAssertTrue(settings.bannedServerIDs.contains("bad-cert"))
        XCTAssertTrue(settings.bannedPlaces.contains(badCert.placeKey))
    }

    func testOwnServersPrioritizedAndPublicServersGatedByConsent() {
        let own = ServerNode(id: "own-1", proto: .vless, title: "Own", host: "own.example.org", port: 443, countryCode: "NL", delayMs: 350, origin: .own)
        let pub = ServerNode(id: "pub-1", proto: .trojan, title: "Pub", host: "pub.example.org", port: 443, countryCode: "DE", delayMs: 40, origin: .publicList)

        let noConsent = FailoverEngine.candidates(ownServers: [own], publicServers: [pub], settings: AppSettings(allowPublicServers: false))
        XCTAssertEqual(noConsent.map(\.id), ["own-1"])

        let withConsent = FailoverEngine.candidates(ownServers: [own], publicServers: [pub], settings: AppSettings(allowPublicServers: true))
        XCTAssertEqual(withConsent.map(\.id), ["own-1", "pub-1"])
    }

    func testKillSwitchWinsWhenNoServerAnswersAndBlocksPause() async {
        let core = StubCore()
        let vpn = StubVPNManagerController()
        let manager = ConnectionManager(core: core, vpnController: vpn)

        let dead = ServerNode(id: "dead", proto: .trojan, title: "Dead", host: "dead.example.org", port: 443, countryCode: "US", origin: .publicList)
        await core.setBehavior(StubBehavior(failStart: true), for: dead.id)

        var settings = AppSettings(allowPublicServers: true, alwaysOnDemand: true, killSwitchEnabled: true)
        let event = await manager.connect(ownServers: [], publicServers: [dead], settings: &settings)

        XCTAssertEqual(event.state, .failed(reason: "kill_switch_blocked"))
        let profile = await vpn.currentProfile()
        XCTAssertTrue(profile.includeAllNetworks)
        XCTAssertTrue(profile.enforceRoutes)
        XCTAssertTrue(profile.isOnDemandEnabled)

        let paused = await manager.pause(minutes: 15, settings: settings)
        XCTAssertFalse(paused)
    }

    func testTogglingOffRestoresExactBaselineVPNProfile() async {
        let core = StubCore()
        let vpn = StubVPNManagerController()
        let manager = ConnectionManager(core: core, vpnController: vpn)

        let onSettings = AppSettings(allowPublicServers: false, alwaysOnDemand: true, killSwitchEnabled: true)
        await manager.applySettings(onSettings)
        var profile = await vpn.currentProfile()
        XCTAssertTrue(profile.isOnDemandEnabled)
        XCTAssertTrue(profile.includeAllNetworks)
        XCTAssertTrue(profile.enforceRoutes)

        let offSettings = AppSettings(allowPublicServers: false, alwaysOnDemand: false, killSwitchEnabled: false)
        await manager.applySettings(offSettings)
        profile = await vpn.currentProfile()
        XCTAssertEqual(profile, .baseline)
    }

    func testOlderSettingsJSONDecodesWithSafeDefaults() throws {
        let legacyJSON = Data("{\"selectedCountryCode\":\"de\"}".utf8)
        let decoded = try JSONDecoder().decode(AppSettings.self, from: legacyJSON)
        XCTAssertEqual(decoded.selectedCountryCode, "DE")
        XCTAssertFalse(decoded.allowPublicServers)
        XCTAssertFalse(decoded.alwaysOnDemand)
        XCTAssertFalse(decoded.killSwitchEnabled)
        XCTAssertFalse(decoded.allowPlaintextOnStrangers)
        XCTAssertEqual(decoded.theme, .dark)
        XCTAssertTrue(decoded.bannedServerIDs.isEmpty)
    }

    func testEncryptedStoreRoundTripAndErase() throws {
        let store = EncryptedStore(backend: InMemorySecureStore())
        let server = ServerNode(proto: .trojan, title: "Test", host: "t.example.org", port: 443, countryCode: "DE", origin: .own)
        try store.saveOwnServers([server])
        try store.saveSettings(AppSettings(selectedCountryCode: "DE", alwaysOnDemand: true))
        XCTAssertEqual(store.loadOwnServers().count, 1)
        XCTAssertTrue(store.loadSettings().alwaysOnDemand)

        store.eraseAll()
        XCTAssertTrue(store.loadOwnServers().isEmpty)
        XCTAssertFalse(store.loadSettings().alwaysOnDemand)
    }

    func testActiveTunnelPayloadRoundTripPreservesStrangerOrigin() throws {
        let suiteName = "org.proxyworkbench.vpn.test.\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suiteName))
        defer { defaults.removePersistentDomain(forName: suiteName) }

        let stranger = ServerNode(
            proto: .trojan,
            title: "Public DE",
            host: "de.example.org",
            port: 443,
            countryCode: "DE",
            origin: .publicList,
            options: ["password": "secret"]
        )
        let payload = ActiveTunnelPayload(
            server: stranger,
            killSwitchEnabled: true,
            allowPlaintextOnStrangers: false
        )
        payload.save(to: defaults)

        let loaded = try XCTUnwrap(ActiveTunnelPayload.load(from: defaults))
        XCTAssertEqual(loaded, payload)
        XCTAssertTrue(loaded.server.origin.isStranger)

        let xrayJSON = try XrayConfigBuilder.buildXrayJSON(
            for: loaded.server,
            allowPlaintextOnStrangers: loaded.allowPlaintextOnStrangers
        )
        let obj = try JSONSerialization.jsonObject(with: Data(xrayJSON.utf8)) as! [String: Any]
        let rules = (obj["routing"] as! [String: Any])["rules"] as! [[String: Any]]
        XCTAssertEqual(rules.count, 1)
        XCTAssertEqual(rules.first?["outboundTag"] as? String, "block")
    }
}
