// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
#if !targetEnvironment(simulator)
import LibXray
#endif

// libXray is process-wide. Only publish the endpoint after ConnectionManager verifies the relay.
actor BrowserCore: Core {
    private var candidate: BrowserProxy?
    private(set) var verified: BrowserProxy?

    func start(config: TunnelStartConfig) throws {
        stop()
        #if targetEnvironment(simulator)
        throw CoreError.coreUnavailable
        #else
        for _ in 0..<3 {
            try Task.checkCancellation()
            let proxy = BrowserProxy()
            let json = try XrayConfigBuilder.buildXrayJSON(for: config.server,
                allowPlaintextOnStrangers: config.allowPlaintextOnStrangers, browserProxy: proxy)
            let result = invokeLibXray(method: "runXray", payload: ["xrayJson": json])
            if result["success"] as? Bool == true {
                candidate = proxy
                return
            }
            _ = invokeLibXray(method: "stopXray", payload: [:])
        }
        throw CoreError.startFailed("xray")
        #endif
    }

    func enableForwarding() async throws {
        guard let candidate, isRunning() else { throw CoreError.coreUnavailable }
        verified = candidate
    }

    func stop() {
        verified = nil
        guard candidate != nil else { return }
        candidate = nil
        #if !targetEnvironment(simulator)
        _ = invokeLibXray(method: "stopXray", payload: [:])
        #endif
    }

    func isRunning() -> Bool {
        #if !targetEnvironment(simulator)
        guard candidate != nil else { return false }
        let response = invokeLibXray(method: "getXrayState", payload: [:])
        return (response["data"] as? [String: Any])?["running"] as? Bool == true
        #else
        return false
        #endif
    }

    func verifyExit(via server: ServerNode, expectedCountry: String?) async -> ExitVerification {
        guard let candidate else { return ExitVerification(ok: false) }
        return await RelayChecks.verifyExit(session: candidate.session(timeout: 6), expectedCountry: expectedCountry)
    }

    func verifySiteCertificates(via server: ServerNode, watchedHosts: [String]) async -> CertificateCheckResult {
        guard let candidate else { return CertificateCheckResult(verdict: .silent) }
        return await RelayChecks.verifySiteCertificates(session: candidate.session(timeout: 3), watchedHosts: watchedHosts)
    }

    func trafficStats() -> TrafficSnapshot { TrafficSnapshot() }
    func probe(server: ServerNode, timeout: TimeInterval) -> ProbeResult { ProbeResult(ok: false) }
}
