// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
#if canImport(NetworkExtension)
import NetworkExtension
#endif

#if canImport(NetworkExtension) && !os(macOS)
/// Packet Tunnel Extension enforcing the <= 50 MB memory budget and running Xray + hev-socks5-tunnel (or StubCore).
public final class PacketTunnelProvider: NEPacketTunnelProvider {
    private var activeCore: (any Core)?

    public override func startTunnel(options: [String: NSObject]?, completionHandler: @escaping (Error?) -> Void) {
        // Keep Go runtime memory strictly inside iOS Network Extension's 50 MB jetsam limit.
        setenv("GOMEMLIMIT", "30MiB", 1)
        setenv("GOGC", "20", 1)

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

        setTunnelNetworkSettings(settings) { [weak self] error in
            guard let self else {
                completionHandler(error)
                return
            }
            if let error {
                completionHandler(error)
                return
            }

            let tunFD = self.resolveTunnelFileDescriptor()
            guard let resolved = self.resolveTunnelPayload(options: options) else {
                completionHandler(CoreError.invalidConfig("missing_server_link"))
                return
            }

            let server = resolved.server
            let killSwitch = resolved.killSwitchEnabled
            let allowPlaintext = resolved.allowPlaintextOnStrangers

            let xrayJSON: String
            do {
                xrayJSON = try XrayConfigBuilder.buildXrayJSON(for: server, allowPlaintextOnStrangers: allowPlaintext)
            } catch {
                completionHandler(error)
                return
            }

            let config = TunnelStartConfig(
                server: server,
                xrayJSON: xrayJSON,
                hevYAML: XrayConfigBuilder.buildHevTunnelYAML(),
                tunFD: tunFD,
                killSwitchEnabled: killSwitch,
                allowPlaintextOnStrangers: allowPlaintext
            )

            let core = self.makeCore()
            self.activeCore = core

            Task {
                do {
                    try await core.start(config: config)
                    completionHandler(nil)
                } catch {
                    await core.stop()
                    completionHandler(error)
                }
            }
        }
    }

    public override func stopTunnel(with reason: NEProviderStopReason, completionHandler: @escaping () -> Void) {
        let core = activeCore
        activeCore = nil
        Task {
            await core?.stop()
            completionHandler()
        }
    }

    public override func handleAppMessage(_ messageData: Data, completionHandler: ((Data?) -> Void)?) {
        guard let action = String(data: messageData, encoding: .utf8) else {
            completionHandler?(nil)
            return
        }
        Task { [weak self] in
            guard let self else {
                completionHandler?(nil)
                return
            }
            switch action {
            case "stats":
                let stats = await self.activeCore?.trafficStats() ?? TrafficSnapshot()
                let payload: [String: Any] = [
                    "rxBytes": stats.rxBytes,
                    "txBytes": stats.txBytes,
                    "rxBps": stats.rxBps,
                    "txBps": stats.txBps,
                ]
                let data = try? JSONSerialization.data(withJSONObject: payload)
                completionHandler?(data)
            case "status":
                let running = await self.activeCore?.isRunning() ?? false
                completionHandler?(Data((running ? "running" : "stopped").utf8))
            default:
                completionHandler?(nil)
            }
        }
    }

    private func makeCore() -> any Core {
        #if USE_REAL_CORE && canImport(LibXray) && canImport(HevSocks5Tunnel)
        return RealTunnelCore()
        #else
        return StubCore()
        #endif
    }

    private func resolveTunnelPayload(options: [String: NSObject]?) -> ActiveTunnelPayload? {
        if let rawLink = options?["serverLink"] as? String {
            let originRaw = options?["serverOrigin"] as? String
            let origin = originRaw.flatMap(ServerOrigin.init(rawValue:)) ?? .own
            if let server = ShareLinkParser.parseShareLink(rawLink, origin: origin) {
                let killSwitch = (options?["killSwitch"] as? Bool) ?? false
                let allowPlaintext = (options?["allowPlaintext"] as? Bool) ?? false
                return ActiveTunnelPayload(
                    server: server,
                    killSwitchEnabled: killSwitch,
                    allowPlaintextOnStrangers: allowPlaintext
                )
            }
        }
        if let proto = protocolConfiguration as? NETunnelProviderProtocol,
           let data = proto.providerConfiguration?["serverPayload"] as? Data,
           let payload = ActiveTunnelPayload.decode(data) {
            return payload
        }
        return ActiveTunnelPayload.load(from: UserDefaults(suiteName: VPNSystemProfile.appGroupID))
    }

    private func resolveTunnelFileDescriptor() -> Int32 {
        if let fd = packetFlow.value(forKeyPath: "socket.fileDescriptor") as? Int32, fd >= 0 {
            return fd
        }
        return -1
    }
}
#endif
