// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

public struct TunnelStartConfig: Equatable, Sendable {
    public let server: ServerNode
    public let xrayJSON: String
    public let hevYAML: String
    public let tunFD: Int32
    public let killSwitchEnabled: Bool
    public let allowPlaintextOnStrangers: Bool

    public init(
        server: ServerNode,
        xrayJSON: String,
        hevYAML: String,
        tunFD: Int32 = -1,
        killSwitchEnabled: Bool = false,
        allowPlaintextOnStrangers: Bool = false
    ) {
        self.server = server
        self.xrayJSON = xrayJSON
        self.hevYAML = hevYAML
        self.tunFD = tunFD
        self.killSwitchEnabled = killSwitchEnabled
        self.allowPlaintextOnStrangers = allowPlaintextOnStrangers
    }
}

public struct ProbeResult: Equatable, Sendable {
    public let ok: Bool
    public let delayMs: Int
    public let errorCode: String?

    public init(ok: Bool, delayMs: Int = 0, errorCode: String? = nil) {
        self.ok = ok
        self.delayMs = delayMs
        self.errorCode = errorCode
    }
}

public struct ExitVerification: Equatable, Sendable {
    public let ok: Bool
    public let exitIP: String
    public let countryCode: String?
    public let matchesExpectedCountry: Bool
    public let changedFromDirectIP: Bool
    public let errorCode: String?

    public init(
        ok: Bool,
        exitIP: String = "",
        countryCode: String? = nil,
        matchesExpectedCountry: Bool = false,
        changedFromDirectIP: Bool = false,
        errorCode: String? = nil
    ) {
        self.ok = ok
        self.exitIP = exitIP
        self.countryCode = countryCode?.uppercased()
        self.matchesExpectedCountry = matchesExpectedCountry
        self.changedFromDirectIP = changedFromDirectIP
        self.errorCode = errorCode
    }
}

public enum CertificateVerdict: String, Equatable, Sendable {
    case genuine
    case forged
    case doubt
    case silent
}

public struct CertificateCheckResult: Equatable, Sendable {
    public let verdict: CertificateVerdict
    public let verifiedSites: [String]
    public let forgedHost: String?

    public init(verdict: CertificateVerdict, verifiedSites: [String] = [], forgedHost: String? = nil) {
        self.verdict = verdict
        self.verifiedSites = verifiedSites
        self.forgedHost = forgedHost
    }

    public var isTrusted: Bool {
        verdict == .genuine && !verifiedSites.isEmpty
    }
}

/// Core protocol isolating tunnel execution so the Simulator and XCTests run with StubCore.
public protocol Core: Sendable {
    func start(config: TunnelStartConfig) async throws
    func enableForwarding() async throws
    func stop() async
    func isRunning() async -> Bool
    func probe(server: ServerNode, timeout: TimeInterval) async -> ProbeResult
    func verifyExit(via server: ServerNode, expectedCountry: String?) async -> ExitVerification
    func verifySiteCertificates(via server: ServerNode, watchedHosts: [String]) async -> CertificateCheckResult
    func trafficStats() async -> TrafficSnapshot
}

public extension Core {
    func enableForwarding() async throws {}
}

public enum CoreError: Error, Equatable, Sendable {
    case startFailed(String)
    case invalidConfig(String)
    case coreUnavailable
}

public struct StubBehavior: Sendable {
    public var probeResult: ProbeResult?
    public var exitResult: ExitVerification?
    public var certResult: CertificateCheckResult?
    public var failStart: Bool

    public init(
        probeResult: ProbeResult? = nil,
        exitResult: ExitVerification? = nil,
        certResult: CertificateCheckResult? = nil,
        failStart: Bool = false
    ) {
        self.probeResult = probeResult
        self.exitResult = exitResult
        self.certResult = certResult
        self.failStart = failStart
    }
}

/// Deterministic in-memory Core implementation for Simulator builds, SwiftUI previews, and XCTests.
public actor StubCore: Core {
    public static let watchedHosts = [
        "wikipedia.org",
        "apple.com",
        "github.com",
        "mozilla.org",
        "microsoft.com",
        "cloudflare.com",
    ]

    private var running = false
    private var currentServer: ServerNode?
    private var behaviors: [String: StubBehavior] = [:]
    private var startHistory: [String] = []
    private var stopCount = 0
    private var stats: TrafficSnapshot
    private let stepDelay: UInt64

    public init(
        stepDelay: UInt64 = 0,
        initialTraffic: TrafficSnapshot = TrafficSnapshot(
            rxBytes: 44 * 1024 * 1024,
            txBytes: 3 * 1024 * 1024,
            rxBps: 18_000_000.0 / 8.0,
            txBps: 100_000.0 / 8.0,
            samples: [0.08, 0.09, 0.08, 0.1, 0.09, 0.11, 0.08, 0.1, 0.12, 0.09, 0.15, 0.92]
        )
    ) {
        self.stats = initialTraffic
        self.stepDelay = stepDelay
    }

    public func setBehavior(_ behavior: StubBehavior, for serverID: String) {
        behaviors[serverID] = behavior
    }

    public func recordedStarts() -> [String] {
        startHistory
    }

    public func recordedStops() -> Int {
        stopCount
    }

    public func start(config: TunnelStartConfig) async throws {
        if stepDelay > 0 { try await Task.sleep(nanoseconds: stepDelay) }
        startHistory.append(config.server.id)
        if behaviors[config.server.id]?.failStart == true {
            running = false
            currentServer = nil
            throw CoreError.startFailed("stub_start_failed")
        }
        running = true
        currentServer = config.server
    }

    public func stop() async {
        running = false
        currentServer = nil
        stopCount += 1
    }

    public func isRunning() async -> Bool {
        running
    }

    public func probe(server: ServerNode, timeout: TimeInterval) async -> ProbeResult {
        if let custom = behaviors[server.id]?.probeResult {
            return custom
        }
        return ProbeResult(ok: true, delayMs: server.delayMs ?? 120)
    }

    public func verifyExit(via server: ServerNode, expectedCountry: String?) async -> ExitVerification {
        if stepDelay > 0 { try? await Task.sleep(nanoseconds: stepDelay) }
        if let custom = behaviors[server.id]?.exitResult {
            let matches = expectedCountry == nil
                || custom.countryCode == expectedCountry?.uppercased()
            return ExitVerification(
                ok: custom.ok && matches && custom.changedFromDirectIP,
                exitIP: custom.exitIP,
                countryCode: custom.countryCode,
                matchesExpectedCountry: matches,
                changedFromDirectIP: custom.changedFromDirectIP,
                errorCode: custom.errorCode ?? (matches ? nil : "country_mismatch")
            )
        }
        let code = server.countryCode ?? expectedCountry?.uppercased() ?? "US"
        let matches = expectedCountry == nil || code == expectedCountry?.uppercased()
        return ExitVerification(
            ok: matches,
            exitIP: "198.51.100.42",
            countryCode: code,
            matchesExpectedCountry: matches,
            changedFromDirectIP: true,
            errorCode: matches ? nil : "country_mismatch"
        )
    }

    public func verifySiteCertificates(via server: ServerNode, watchedHosts: [String]) async -> CertificateCheckResult {
        if let custom = behaviors[server.id]?.certResult {
            return custom
        }
        return CertificateCheckResult(verdict: .genuine, verifiedSites: watchedHosts)
    }

    public func trafficStats() async -> TrafficSnapshot {
        guard running else { return TrafficSnapshot() }
        return stats
    }

    public func updateTraffic(_ snapshot: TrafficSnapshot) {
        stats = snapshot
    }
}
