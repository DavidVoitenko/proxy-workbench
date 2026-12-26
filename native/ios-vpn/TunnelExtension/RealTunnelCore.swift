// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import Network

#if USE_REAL_CORE && canImport(LibXray) && canImport(HevSocks5Tunnel)
import HevSocks5Tunnel
import LibXray

/// Real native tunnel engine combining XTLS/libXray (MPL-2.0) and heiher/hev-socks5-tunnel (MIT).
public actor RealTunnelCore: Core {
    private var running = false
    private var hevThread: Thread?

    private let tunFD: Int32
    private var yaml = Data()
    public init(tunFD: Int32) { self.tunFD = tunFD }

    public func start(config: TunnelStartConfig) async throws {
        guard tunFD >= 0, hevThread == nil else {
            throw CoreError.invalidConfig("invalid_tun_fd")
        }
        let response = invokeLibXray(method: "runXray", payload: ["xrayJson": config.xrayJSON])
        guard response["success"] as? Bool == true else {
            throw CoreError.startFailed("libxray_start_failed")
        }
        yaml = Data(config.hevYAML.utf8)
        running = true
    }

    public func enableForwarding() async throws {
        guard running, hevThread == nil else { throw CoreError.coreUnavailable }
        let yamlData = yaml
        let tunFD = self.tunFD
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
    }

    public func stop() async {
        if let thread = hevThread {
            if !thread.isFinished { hev_socks5_tunnel_quit() }
            // The C library has process-wide state. Never start a second worker over it.
            let deadline = ContinuousClock.now + .seconds(2)
            while !thread.isFinished && ContinuousClock.now < deadline {
                try? await Task.sleep(nanoseconds: 20_000_000)
            }
            if thread.isFinished { hevThread = nil }
        }
        _ = invokeLibXray(method: "stopXray", payload: [:])
        running = false
    }

    public func isRunning() async -> Bool {
        let response = invokeLibXray(method: "getXrayState", payload: [:])
        if let data = response["data"] as? [String: Any], let state = data["running"] as? Bool {
            return running && state && hevThread?.isFinished == false
        }
        return false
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

    private func probeSession(timeout: TimeInterval) -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = timeout
        config.timeoutIntervalForResource = timeout
        config.urlCache = nil
        config.httpCookieStorage = nil
        let port = XrayConfigBuilder.localSocksPort
        if #available(iOS 17, *) {
            var proxy = ProxyConfiguration(socksv5Proxy: .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: UInt16(port))!))
            proxy.allowFailover = false
            config.proxyConfigurations = [proxy]
        } else {
            config.connectionProxyDictionary = ["SOCKSEnable": 1, "SOCKSProxy": "127.0.0.1", "SOCKSPort": port]
        }
        return URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
    }

    public func verifyExit(via server: ServerNode, expectedCountry: String?) async -> ExitVerification {
        guard running else { return ExitVerification(ok: false) }
        let session = probeSession(timeout: 6)
        defer { session.invalidateAndCancel() }
        do {
            let url = URL(string: "https://1.1.1.1/cdn-cgi/trace")!
            let (bytes, response) = try await session.bytes(from: url)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else { return ExitVerification(ok: false) }
            var body = Data()
            for try await byte in bytes {
                guard body.count < 4096 else { return ExitVerification(ok: false) }
                body.append(byte)
            }
            return ExitTrace.parse(body, expectedCountry: expectedCountry, throughProxy: true)
        } catch { return ExitVerification(ok: false, errorCode: "exit_unreachable") }
    }

    public func verifySiteCertificates(via server: ServerNode, watchedHosts: [String]) async -> CertificateCheckResult {
        var verified = [String]()
        let session = probeSession(timeout: 3)
        defer { session.invalidateAndCancel() }
        for host in watchedHosts.prefix(6) {
            guard running, !Task.isCancelled, let url = URL(string: "https://\(host)/") else { break }
            var request = URLRequest(url: url)
            request.httpMethod = "HEAD"
            do {
                let (_, response) = try await session.data(for: request)
                if response.url?.host == host, response is HTTPURLResponse { verified.append(host) }
            } catch let err as URLError {
                if [.serverCertificateUntrusted, .serverCertificateHasBadDate, .serverCertificateHasUnknownRoot,
                    .serverCertificateNotYetValid, .secureConnectionFailed].contains(err.code) {
                    return CertificateCheckResult(verdict: .forged, verifiedSites: verified, forgedHost: host)
                }
            } catch { continue }
        }
        return CertificateCheckResult(verdict: verified.isEmpty ? .silent : .genuine, verifiedSites: verified)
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
