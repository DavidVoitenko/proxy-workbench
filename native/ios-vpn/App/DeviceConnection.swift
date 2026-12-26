// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import NetworkExtension

extension AppleVPNManagerController: ClientConnection {
    func connect(ownServers: [ServerNode], publicServers: [ServerNode], settings: inout AppSettings,
                 excludeCurrent: Bool) async -> ConnectionEvent {
        let excluded = excludeCurrent ? Set([lastServerID].compactMap { $0 }) : []
        guard let plan = TunnelPlan(own: ownServers, shared: publicServers, settings: settings, excluding: excluded) else {
            if excludeCurrent { return await event() }
            return ConnectionEvent(state: .failed(reason: settings.killSwitchEnabled ? "kill_switch_no_server" : "no_server_available"),
                                   newlyBannedIDs: [], newlyBannedPlaces: [])
        }
        do {
            try Task.checkCancellation()
            try plan.save(to: KeychainSecureStore.tunnel)
            currentPlan = plan
            try await applyProfile(.from(settings: settings))
            try Task.checkCancellation()
            guard let connection = manager?.connection as? NETunnelProviderSession else { throw CoreError.coreUnavailable }
            switch connection.status {
            case .connected, .reasserting:
                // Change servers inside the existing tunnel so its routes stay installed.
                try connection.sendProviderMessage(Data("reload".utf8))
            case .connecting:
                break
            default:
                try connection.startVPNTunnel()
            }
            return ConnectionEvent(state: .verifyingExit(server: plan.servers[0]),
                                   newlyBannedIDs: [], newlyBannedPlaces: [])
        } catch {
            return ConnectionEvent(state: .failed(reason: "profile_failed"), newlyBannedIDs: [], newlyBannedPlaces: [])
        }
    }

    private func event() async -> ConnectionEvent {
        ConnectionEvent(state: await currentState(), newlyBannedIDs: [], newlyBannedPlaces: [])
    }

    func applySettings(_ settings: AppSettings) async -> Bool {
        let store = KeychainSecureStore.tunnel
        if let plan = currentPlan ?? TunnelPlan.load(from: store),
           !settings.allowPublicServers && plan.servers.contains(where: { $0.origin.isStranger }) {
            await disconnect()
        }
        do {
            try await applyProfile(.from(settings: settings))
            return true
        } catch { return false }
    }

    func disconnect() async {
        KeychainSecureStore.tunnel.delete(key: TunnelPlan.storageKey)
        currentPlan = nil
        lastServerID = nil
        if manager?.isOnDemandEnabled == true {
            manager?.isOnDemandEnabled = false
            try? await manager?.saveToPreferences()
        }
        manager?.connection.stopVPNTunnel()
    }

    func currentState() async -> ConnectionState {
        if manager == nil {
            manager = try? await NETunnelProviderManager.loadAllFromPreferences().first {
                ($0.protocolConfiguration as? NETunnelProviderProtocol)?.providerBundleIdentifier == Self.tunnelBundleID
            }
        }
        guard let connection = manager?.connection as? NETunnelProviderSession,
              let plan = currentPlan ?? TunnelPlan.load(from: KeychainSecureStore.tunnel) else { return .disconnected }
        currentPlan = plan
        switch connection.status {
        case .connecting, .reasserting: return .reconnecting(reason: "verifying")
        case .connected: break
        default: return .disconnected
        }

        // A provider can disappear before it replies. Bound the wait and ignore late replies.
        let replies = AsyncStream<Data> { continuation in
            let timeout = Task {
                try? await Task.sleep(nanoseconds: 2_000_000_000)
                continuation.finish()
            }
            continuation.onTermination = { _ in timeout.cancel() }
            do {
                try connection.sendProviderMessage(Data("status".utf8)) { response in
                    if let response, response.count <= 4096 { continuation.yield(response) }
                    continuation.finish()
                }
            } catch { continuation.finish() }
        }
        for await data in replies {
            if connection.status == .connected, currentPlan?.id == plan.id,
               let report = try? JSONDecoder().decode(TunnelReport.self, from: data),
               let session = report.session(in: plan) {
                lastServerID = session.server.id
                return .connected(session)
            }
        }
        return .reconnecting(reason: "verifying")
    }
}
