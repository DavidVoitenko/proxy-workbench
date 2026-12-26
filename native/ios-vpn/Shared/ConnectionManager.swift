// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

public struct ConnectionEvent: Equatable, Sendable {
    public let state: ConnectionState
    public let newlyBannedIDs: Set<String>
    public let newlyBannedPlaces: Set<String>
}

protocol ClientConnection: Sendable {
    func connect(ownServers: [ServerNode], publicServers: [ServerNode], settings: inout AppSettings,
                 excludeCurrent: Bool) async -> ConnectionEvent
    func disconnect() async
    func currentState() async -> ConnectionState
    func applySettings(_ settings: AppSettings) async -> Bool
}

/// Orchestrates connection, pre-connected exit/certificate verification, failover, and kill-switch protection.
public actor ConnectionManager: ClientConnection {
    private let core: any Core
    private let vpnController: any VPNManagerControlling
    private var state: ConnectionState = .disconnected
    private var failedInSession: Set<String> = []
    private var activeServer: ServerNode?

    public init(core: any Core, vpnController: any VPNManagerControlling = StubVPNManagerController()) {
        self.core = core
        self.vpnController = vpnController
    }

    public func currentState() -> ConnectionState {
        state
    }

    /// Connects through the first candidate that passes start, exit verification, and certificate checks.
    @discardableResult
    public func connect(
        ownServers: [ServerNode],
        publicServers: [ServerNode],
        settings: inout AppSettings,
        excludeCurrent: Bool = false
    ) async -> ConnectionEvent {
        if excludeCurrent, let current = activeServer {
            failedInSession.insert(current.id)
        }
        let pool = FailoverEngine.candidates(
            ownServers: ownServers,
            publicServers: publicServers,
            settings: settings,
            excluding: failedInSession
        )
        guard !pool.isEmpty else {
            await core.stop()
            activeServer = nil
            // Protection always wins: never report connected or allow direct bypass when kill switch is on.
            let reason = settings.killSwitchEnabled ? "kill_switch_no_server" : "no_server_available"
            state = .failed(reason: reason)
            try? await vpnController.applyProfile(VPNSystemProfile.from(settings: settings))
            return ConnectionEvent(state: state, newlyBannedIDs: [], newlyBannedPlaces: [])
        }

        guard await applySettings(settings) else {
            state = .failed(reason: "profile_failed")
            return ConnectionEvent(state: state, newlyBannedIDs: [], newlyBannedPlaces: [])
        }

        var newlyBannedIDs: Set<String> = []
        var newlyBannedPlaces: Set<String> = []

        for (index, candidate) in pool.enumerated() {
            if Task.isCancelled { break }
            if settings.bannedPlaces.contains(candidate.placeKey) { continue }
            state = .findingServer(checked: index + 1, total: pool.count)

            let xrayJSON: String
            do {
                xrayJSON = try XrayConfigBuilder.buildXrayJSON(
                    for: candidate,
                    allowPlaintextOnStrangers: settings.allowPlaintextOnStrangers
                )
            } catch {
                failedInSession.insert(candidate.id)
                continue
            }

            let config = TunnelStartConfig(
                server: candidate,
                xrayJSON: xrayJSON,
                hevYAML: XrayConfigBuilder.buildHevTunnelYAML(),
                tunFD: -1,
                killSwitchEnabled: settings.killSwitchEnabled,
                allowPlaintextOnStrangers: settings.allowPlaintextOnStrangers
            )

            do {
                try await core.start(config: config)
            } catch {
                failedInSession.insert(candidate.id)
                continue
            }

            state = .verifyingExit(server: candidate)
            let exit = await core.verifyExit(via: candidate, expectedCountry: settings.selectedCountryCode)
            guard exit.ok, exit.changedFromDirectIP, exit.matchesExpectedCountry else {
                await core.stop()
                failedInSession.insert(candidate.id)
                continue
            }

            // Keep packets off a new relay until both live checks pass.
            let certOK: Bool
            do {
                let certResult = await core.verifySiteCertificates(via: candidate, watchedHosts: FailoverEngine.watchedHosts)
                if certResult.verdict == .forged || certResult.verdict == .doubt {
                    await core.stop()
                    failedInSession.insert(candidate.id)
                    settings.bannedServerIDs.insert(candidate.id)
                    settings.bannedPlaces.insert(candidate.placeKey)
                    newlyBannedIDs.insert(candidate.id)
                    newlyBannedPlaces.insert(candidate.placeKey)
                    continue
                }
                certOK = certResult.isTrusted
                if !certOK {
                    await core.stop()
                    failedInSession.insert(candidate.id)
                    continue
                }
            }

            do {
                try Task.checkCancellation()
                try await core.enableForwarding()
                try Task.checkCancellation()
            } catch {
                await core.stop()
                failedInSession.insert(candidate.id)
                continue
            }
            let traffic = await core.trafficStats()
            let session = ActiveSession(
                server: candidate,
                verifiedExitCountry: exit.countryCode ?? candidate.countryCode,
                verifiedExitIP: exit.exitIP,
                certificatesVerified: certOK,
                connectedAt: Date(),
                traffic: traffic
            )
            activeServer = candidate
            state = .connected(session)
            return ConnectionEvent(
                state: state,
                newlyBannedIDs: newlyBannedIDs,
                newlyBannedPlaces: newlyBannedPlaces
            )
        }

        await core.stop()
        activeServer = nil
        let reason = settings.killSwitchEnabled ? "kill_switch_blocked" : "no_server_answered"
        state = .failed(reason: reason)
        return ConnectionEvent(
            state: state,
            newlyBannedIDs: newlyBannedIDs,
            newlyBannedPlaces: newlyBannedPlaces
        )
    }

    public func disconnect() async {
        await core.stop()
        activeServer = nil
        failedInSession.removeAll()
        state = .disconnected
    }

    /// Pauses the tunnel only when kill switch protection is off; protection wins otherwise.
    public func pause(minutes: Int, settings: AppSettings, now: Date = Date()) async -> Bool {
        guard !settings.killSwitchEnabled else {
            return false
        }
        await core.stop()
        activeServer = nil
        let clamped = max(1, min(minutes, 240))
        state = .paused(until: now.addingTimeInterval(TimeInterval(clamped * 60)))
        return true
    }

    /// Handles an active server drop or forged cert discovered mid-session by failing over automatically.
    public func handleActiveDrop(
        ownServers: [ServerNode],
        publicServers: [ServerNode],
        settings: inout AppSettings,
        reason: String
    ) async -> ConnectionEvent {
        state = .reconnecting(reason: reason)
        if let current = activeServer {
            failedInSession.insert(current.id)
            if reason == "forged_certificate" {
                settings.bannedServerIDs.insert(current.id)
                settings.bannedPlaces.insert(current.placeKey)
            }
        }
        await core.stop()
        activeServer = nil
        return await connect(ownServers: ownServers, publicServers: publicServers, settings: &settings, excludeCurrent: false)
    }

    public func recheck(expectedCountry: String?, checkSites: Bool) async -> String? {
        guard let server = activeServer, await core.isRunning() else { return "core_stopped" }
        let exit = await core.verifyExit(via: server, expectedCountry: expectedCountry)
        guard exit.ok && exit.matchesExpectedCountry && exit.changedFromDirectIP else { return "exit_unreachable" }
        if checkSites {
            let sites = await core.verifySiteCertificates(via: server, watchedHosts: FailoverEngine.watchedHosts)
            if sites.verdict == .forged || sites.verdict == .doubt { return "forged_certificate" }
            if !sites.isTrusted { return "no_trusted_site" }
        }
        return nil
    }

    public func resetSessionFailures() {
        failedInSession.removeAll()
    }

    @discardableResult
    public func applySettings(_ settings: AppSettings) async -> Bool {
        do {
            try await vpnController.applyProfile(VPNSystemProfile.from(settings: settings))
            return true
        } catch { return false }
    }

    public func currentVPNProfile() async -> VPNSystemProfile {
        await vpnController.currentProfile()
    }

    public func refreshTraffic() async -> TrafficSnapshot {
        let stats = await core.trafficStats()
        if case .connected(var session) = state {
            session.traffic = stats
            state = .connected(session)
        }
        return stats
    }
}
