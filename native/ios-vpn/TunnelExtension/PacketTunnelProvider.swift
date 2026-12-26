// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import NetworkExtension

public final class PacketTunnelProvider: NEPacketTunnelProvider {
    private var worker: TunnelWorker?
    private var task: Task<Void, Never>?

    public override func startTunnel(options: [String: NSObject]?, completionHandler: @escaping (Error?) -> Void) {
        #if USE_REAL_CORE && canImport(LibXray) && canImport(HevSocks5Tunnel) && !targetEnvironment(simulator)
        guard let plan = TunnelPlan.load(from: KeychainSecureStore.tunnel) else {
            completionHandler(CoreError.invalidConfig("missing_plan"))
            return
        }
        let settings = NEPacketTunnelNetworkSettings(tunnelRemoteAddress: "198.18.0.2")
        settings.mtu = NSNumber(value: XrayConfigBuilder.tunnelMTU)
        let ipv4 = NEIPv4Settings(addresses: ["198.18.0.1"], subnetMasks: ["255.255.255.252"])
        ipv4.includedRoutes = [NEIPv4Route.default()]
        settings.ipv4Settings = ipv4
        let ipv6 = NEIPv6Settings(addresses: ["fd00::1"], networkPrefixLengths: [126])
        ipv6.includedRoutes = [NEIPv6Route.default()]
        settings.ipv6Settings = ipv6
        let dns = NEDNSSettings(servers: ["1.1.1.1", "8.8.8.8"])
        dns.matchDomains = [""]
        settings.dnsSettings = dns
        task = Task {
            do {
                try await setTunnelNetworkSettings(settings)
                try Task.checkCancellation()
                guard let fd = packetFlow.value(forKeyPath: "socket.fileDescriptor") as? Int32, fd >= 0 else {
                    throw CoreError.invalidConfig("invalid_tun_fd")
                }
                let worker = TunnelWorker(core: RealTunnelCore(tunFD: fd), plan: plan)
                self.worker = worker
                // Keep default routes installed during checks and every failover.
                completionHandler(nil)
                await worker.run()
            } catch {
                completionHandler(error)
            }
        }
        #else
        // Never start a device VPN backed by the simulator stub.
        completionHandler(CoreError.coreUnavailable)
        #endif
    }

    public override func stopTunnel(with reason: NEProviderStopReason, completionHandler: @escaping () -> Void) {
        let active = task
        active?.cancel()
        task = nil
        worker = nil
        Task {
            await active?.value
            completionHandler()
        }
    }

    public override func handleAppMessage(_ messageData: Data, completionHandler: ((Data?) -> Void)?) {
        guard messageData.count <= 16, let worker else {
            completionHandler?(nil)
            return
        }
        Task {
            if messageData == Data("reload".utf8) {
                await worker.reload()
                completionHandler?(nil)
            } else if messageData == Data("status".utf8) {
                completionHandler?(await worker.report())
            } else {
                completionHandler?(nil)
            }
        }
    }
}
