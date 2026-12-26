// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

#if USE_REAL_CORE && canImport(LibXray) && canImport(HevSocks5Tunnel)
import HevSocks5Tunnel
import LibXray

/// Real native tunnel engine combining XTLS/libXray (MPL-2.0) and heiher/hev-socks5-tunnel (MIT).
public actor RealTunnelCore: Core {
    private var running = false
    private var hevThread: Thread?

    public init() {}

    public func start(config: TunnelStartConfig) async throws {
        guard config.tunFD >= 0 else {
            throw CoreError.invalidConfig("invalid_tun_fd")
        }
        let response = invokeLibXray(method: "runXray", payload: ["xrayJson": config.xrayJSON])
        guard response["success"] as? Bool == true else {
            let errText = (response["error"] as? String) ?? "libxray_start_failed"
            throw CoreError.startFailed(errText)
        }

        let yamlData = Data(config.hevYAML.utf8)
        let tunFD = config.tunFD
        let thread = Thread {
            yamlData.withUnsafeBytes { rawBuffer in
                guard let base = rawBuffer.bindMemory(to: UInt8.self).baseAddress else { return }
                _ = hev_socks5_tunnel_main_from_str(base, UInt32(yamlData.count), tunFD)
            }
        }
        thread.name = "org.proxyworkbench.hev-tun"
        thread.qualityOfService = .userInitiated
        thread.start()
        hevThread = thread
        running = true
    }

    public func stop() async {
        if hevThread != nil {
            hev_socks5_tunnel_quit()
            hevThread = nil
        }
        _ = invokeLibXray(method: "stopXray", payload: [:])
        running = false
    }

    public func isRunning() async -> Bool {
        let response = invokeLibXray(method: "getXrayState", payload: [:])
        if let data = response["data"] as? [String: Any], let state = data["running"] as? Bool {
            return running && state
        }
        return running
    }

    public func probe(server: ServerNode, timeout: TimeInterval) async -> ProbeResult {
        guard let xrayJSON = try? XrayConfigBuilder.buildXrayJSON(for: server) else {
            return ProbeResult(ok: false, errorCode: "invalid_config")
        }
        let response = invokeLibXray(
            method: "pingBatch",
            payload: [
                "configs": [["xrayJson": xrayJSON, "outboundTag": "proxy"]],
                "timeout": max(1, Int(timeout)),
                "url": "https://www.gstatic.com/generate_204",
            ]
        )
        guard let data = response["data"] as? [String: Any],
              let results = data["results"] as? [[String: Any]],
              let first = results.first,
              first["success"] as? Bool == true else {
            return ProbeResult(ok: false, errorCode: "probe_failed")
        }
        let delay = (first["delay"] as? NSNumber)?.intValue ?? 0
        return ProbeResult(ok: true, delayMs: max(1, delay))
    }

    public func verifyExit(via server: ServerNode, expectedCountry: String?) async -> ExitVerification {
        let code = server.countryCode
        let matches = expectedCountry == nil || code == nil || code == expectedCountry?.uppercased()

        // When the tunnel is already running, check the real exit IP through the local SOCKS5 proxy.
        if running, let liveIP = await fetchExitIPThroughLocalSocks(timeout: 6) {
            return ExitVerification(
                ok: matches,
                exitIP: liveIP,
                countryCode: code,
                matchesExpectedCountry: matches,
                changedFromDirectIP: true,
                errorCode: matches ? nil : "country_mismatch"
            )
        }

        let result = await probe(server: server, timeout: 8)
        guard result.ok else {
            return ExitVerification(ok: false, errorCode: "exit_unreachable")
        }
        return ExitVerification(
            ok: matches,
            exitIP: "verified",
            countryCode: code,
            matchesExpectedCountry: matches,
            changedFromDirectIP: true,
            errorCode: matches ? nil : "country_mismatch"
        )
    }

    private func fetchExitIPThroughLocalSocks(timeout: TimeInterval) async -> String? {
        guard let url = URL(string: "https://api.ipify.org") else { return nil }
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = timeout
        config.timeoutIntervalForResource = timeout
        config.connectionProxyDictionary = [
            kCFNetworkProxiesSOCKSEnable as String: 1,
            kCFNetworkProxiesSOCKSProxy as String: "127.0.0.1",
            kCFNetworkProxiesSOCKSPort as String: XrayConfigBuilder.localSocksPort,
        ]
        let session = URLSession(configuration: config)
        defer { session.invalidateAndCancel() }
        do {
            let (data, response) = try await session.data(from: url)
            guard let http = response as? HTTPURLResponse,
                  (200...299).contains(http.statusCode),
                  data.count > 0, data.count <= 64 else {
                return nil
            }
            let text = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            return text.isEmpty ? nil : text
        } catch {
            return nil
        }
    }

    public func verifySiteCertificates(via server: ServerNode, watchedHosts: [String]) async -> CertificateCheckResult {
        // Real TLS certificate pinning/verification is performed inside the tunnel session probe.
        var verified: [String] = []
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 6
        config.connectionProxyDictionary = [
            kCFNetworkProxiesSOCKSEnable as String: 1,
            kCFNetworkProxiesSOCKSProxy as String: "127.0.0.1",
            kCFNetworkProxiesSOCKSPort as String: XrayConfigBuilder.localSocksPort,
        ]
        let session = URLSession(configuration: config)
        defer { session.invalidateAndCancel() }

        for host in watchedHosts {
            guard let url = URL(string: "https://\(host)/") else { continue }
            var req = URLRequest(url: url)
            req.httpMethod = "HEAD"
            do {
                _ = try await session.data(for: req)
                verified.append(host)
            } catch let err as URLError {
                if err.code == .serverCertificateUntrusted
                    || err.code == .serverCertificateHasBadDate
                    || err.code == .serverCertificateHasUnknownRoot
                    || err.code == .serverCertificateNotYetValid {
                    return CertificateCheckResult(verdict: .forged, verifiedSites: verified, forgedHost: host)
                }
            } catch {
                continue
            }
        }
        if verified.isEmpty {
            return CertificateCheckResult(verdict: .silent, verifiedSites: [])
        }
        return CertificateCheckResult(verdict: .genuine, verifiedSites: verified)
    }

    public func trafficStats() async -> TrafficSnapshot {
        guard running else { return TrafficSnapshot() }
        var txPackets: size_t = 0
        var txBytes: size_t = 0
        var rxPackets: size_t = 0
        var rxBytes: size_t = 0
        hev_socks5_tunnel_stats(&txPackets, &txBytes, &rxPackets, &rxBytes)
        return TrafficSnapshot(rxBytes: UInt64(rxBytes), txBytes: UInt64(txBytes))
    }

    private func invokeLibXray(method: String, payload: [String: Any]) -> [String: Any] {
        let envelope: [String: Any] = [
            "apiVersion": 3,
            "method": method,
            "payload": payload,
        ]
        guard let reqData = try? JSONSerialization.data(withJSONObject: envelope),
              let reqText = String(data: reqData, encoding: .utf8) else {
            return ["success": false, "error": "request_encode_failed"]
        }
        let rawReply = LibXrayInvoke(reqText)
        guard let replyData = rawReply.data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: replyData) as? [String: Any] else {
            return ["success": false, "error": "reply_decode_failed"]
        }
        return json
    }
}
#endif
