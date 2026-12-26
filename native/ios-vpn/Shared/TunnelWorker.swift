// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

// Runs inside the extension, including while the host app is suspended.
actor TunnelWorker {
    private let manager: ConnectionManager
    private var plan: TunnelPlan
    private var needsReload = false

    init(core: any Core, plan: TunnelPlan) {
        self.manager = ConnectionManager(core: core)
        self.plan = plan
    }

    func reload() { needsReload = true }

    func report() async -> Data? {
        guard !needsReload, case .connected = await manager.currentState() else { return nil }
        _ = await manager.refreshTraffic()
        guard case .connected(let session) = await manager.currentState() else { return nil }
        return try? JSONEncoder().encode(TunnelReport(plan: plan, session: session))
    }

    func run() async {
        var settings = plan.settings
        var check = 0
        var delay = 0
        while !Task.isCancelled {
            if needsReload {
                await manager.disconnect()
                guard let updated = TunnelPlan.load(from: KeychainSecureStore.tunnel) else { break }
                plan = updated
                settings = updated.settings
                needsReload = false
                delay = 0
            }
            if delay > 0 {
                do { try await Task.sleep(nanoseconds: 1_000_000_000) } catch { break }
                delay -= 1
                continue
            }
            let own = plan.servers.filter { !$0.origin.isStranger }
            let shared = plan.servers.filter { $0.origin.isStranger }
            if await manager.currentState().isConnected {
                check += 1
                if let reason = await manager.recheck(expectedCountry: plan.country, checkSites: check % 10 == 0) {
                    _ = await manager.handleActiveDrop(ownServers: own, publicServers: shared,
                                                       settings: &settings, reason: reason)
                }
            } else {
                await manager.resetSessionFailures()
                _ = await manager.connect(ownServers: own, publicServers: shared, settings: &settings)
            }
            delay = await manager.currentState().isConnected ? 30 : 10
        }
        await manager.disconnect()
    }
}
