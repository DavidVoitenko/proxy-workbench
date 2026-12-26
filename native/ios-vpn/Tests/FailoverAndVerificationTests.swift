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
    func testExitRequiresRealProxiedTraceAndExpectedCountry() {
        let reply = Data("ip=203.0.113.8\nloc=FR\n".utf8)
        XCTAssertFalse(ExitTrace.parse(reply, expectedCountry: nil, throughProxy: false).ok)
        XCTAssertFalse(ExitTrace.parse(reply, expectedCountry: "DE", throughProxy: true).ok)
        XCTAssertEqual(ExitTrace.parse(reply, expectedCountry: "FR", throughProxy: true).exitIP, "203.0.113.8")
        for bad in ["verified", "ip=bad\nloc=FR", "ip=1.1.1.1", "loc=FR\nloc=BE\nip=1.1.1.1"] {
            XCTAssertFalse(ExitTrace.parse(Data(bad.utf8), expectedCountry: nil, throughProxy: true).ok)
        }
    }

    func testDevicePlanRequiresConsentAndMatchingVerifiedReport() throws {
        let server = ServerNode(proto: .trojan, title: "Test", host: "relay.invalid",
                                port: 443, countryCode: "FR", origin: .publicList)
        XCTAssertNil(TunnelPlan(own: [], shared: [server], settings: .default))
        XCTAssertNil(TunnelPlan(own: [server], shared: [], settings: .default))
        let settings = AppSettings(selectedCountryCode: "FR", allowPublicServers: true, killSwitchEnabled: true)
        let plan = try XCTUnwrap(TunnelPlan(own: [], shared: [server], settings: settings))
        let store = InMemorySecureStore()
        try plan.save(to: store)
        XCTAssertEqual(TunnelPlan.load(from: store), plan)
        let session = ActiveSession(server: server, verifiedExitCountry: "FR",
                                    verifiedExitIP: "203.0.113.8", certificatesVerified: true)
        let report = TunnelReport(plan: plan, session: session)
        XCTAssertEqual(report.session(in: plan), session)
        let replacement = try XCTUnwrap(TunnelPlan(own: [], shared: [server], settings: settings))
        XCTAssertNil(report.session(in: replacement))
        let forged = ActiveSession(server: server, verifiedExitCountry: "FR",
                                   verifiedExitIP: "203.0.113.8", certificatesVerified: false)
        XCTAssertNil(TunnelReport(plan: plan, session: forged).session(in: plan))
        try store.write(key: TunnelPlan.storageKey, data: Data(repeating: 1, count: TunnelPlan.maxBytes + 1))
        XCTAssertNil(TunnelPlan.load(from: store))
    }

    func testForgedCertificateOnOwnRelayBlocksSamePlaceAndFailsOver() async {
        let core = StubCore()
        let manager = ConnectionManager(core: core)
        let nodes = ["bad", "bad", "good"].enumerated().map { index, name in
            ServerNode(id: String(index), proto: .trojan, title: name, host: name + ".invalid",
                       port: 443, delayMs: index + 10)
        }
        var settings = AppSettings(killSwitchEnabled: true)
        await core.setBehavior(StubBehavior(certResult: .init(verdict: .forged)), for: nodes[0].id)
        let event = await manager.connect(ownServers: nodes, publicServers: [], settings: &settings)
        XCTAssertEqual(event.state.activeServer?.id, nodes[2].id)
        let starts = await core.recordedStarts()
        XCTAssertEqual(starts, ["0", "2"])
        XCTAssertTrue(settings.bannedPlaces.contains(nodes[0].placeKey))
    }

    func testFailoverAfterRecheckKeepsProtectionAndDoesNotReuseBadRelay() async {
        let core = StubCore()
        let manager = ConnectionManager(core: core)
        let nodes = (1...2).map { (index: Int) in
            ServerNode(proto: .trojan, title: "Test", host: "s\(index).invalid",
                       port: 443, delayMs: index, origin: .publicList)
        }
        var settings = AppSettings(allowPublicServers: true, alwaysOnDemand: true, killSwitchEnabled: true)
        _ = await manager.connect(ownServers: [], publicServers: nodes, settings: &settings)
        await core.setBehavior(StubBehavior(certResult: .init(verdict: .forged)), for: nodes[0].id)
        let failure = await manager.recheck(expectedCountry: nil, checkSites: true)
        XCTAssertEqual(failure, "forged_certificate")
        let event = await manager.handleActiveDrop(ownServers: [], publicServers: nodes,
                                                    settings: &settings, reason: failure ?? "")
        XCTAssertEqual(event.state.activeServer?.id, nodes[1].id)
        XCTAssertTrue(settings.bannedServerIDs.contains(nodes[0].id))
        let profile = await manager.currentVPNProfile()
        XCTAssertTrue(profile.includeAllNetworks && profile.enforceRoutes && profile.isOnDemandEnabled)
    }

    func testProfileFailureNeverStartsCore() async {
        let core = StubCore()
        let manager = ConnectionManager(core: core, vpnController: RejectedProfile())
        var settings = AppSettings(killSwitchEnabled: true)
        let own = ServerNode(proto: .trojan, title: "Test", host: "example.invalid", port: 443)
        let event = await manager.connect(ownServers: [own], publicServers: [], settings: &settings)
        XCTAssertEqual(event.state, .failed(reason: "profile_failed"))
        let starts = await core.recordedStarts()
        XCTAssertTrue(starts.isEmpty)
    }
}

private struct RejectedProfile: VPNManagerControlling {
    func applyProfile(_ profile: VPNSystemProfile) async throws { throw CoreError.coreUnavailable }
    func currentProfile() async -> VPNSystemProfile { .baseline }
}
