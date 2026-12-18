// NetworkExtension's built-in IKEv2 client. There is no packet proxy, helper
// daemon or application keychain entry.
import Foundation
import NetworkExtension
import Security

let identifier = "org.proxyworkbench.app.PersonalVPN"
let serviceName = "Proxy Workbench · IKEv2"
let vpnEntitlement = "com.apple.developer.networking.vpn.api"

func authorizedApp() -> Bool {
    guard Bundle.main.bundleIdentifier == identifier,
          let expected = Bundle.main.object(forInfoDictionaryKey: "WorkbenchTeam") as? String,
          expected.range(of: #"^[A-Z0-9]{10}$"#, options: .regularExpression) != nil,
          let task = SecTaskCreateFromSelf(nil) else { return false }
    func entitlement(_ key: String) -> Any? {
        SecTaskCopyValueForEntitlement(task, key as CFString, nil)
    }
    return entitlement(vpnEntitlement) as? [String] == ["allow-vpn"]
        && entitlement("com.apple.developer.team-identifier") as? String == expected
        && entitlement("com.apple.application-identifier") as? String == expected + "." + identifier
        && entitlement("com.apple.security.get-task-allow") as? Bool != true
}

enum VPNProblem: Error {
    case invalidInput, differentProfile, changed, busy, invalidPassword, inactive
}

struct Account: Equatable {
    let host: String
    let user: String

    init(host: String, user: String) throws {
        let labels = host.split(separator: ".", omittingEmptySubsequences: false)
        guard !host.isEmpty, host.utf8.count <= 253, labels.count > 1,
              labels.last!.utf8.contains(where: { (65...90).contains($0) || (97...122).contains($0) }),
              labels.allSatisfy({ label in
                  (1...63).contains(label.utf8.count) && label.first != "-" && label.last != "-"
                      && label.utf8.allSatisfy { (48...57).contains($0) || (65...90).contains($0)
                          || (97...122).contains($0) || $0 == 45 }
              }),
              (1...128).contains(user.utf8.count), user.utf8.allSatisfy({ (33...126).contains($0) })
        else { throw VPNProblem.invalidInput }
        self.host = host.lowercased()
        self.user = user
    }

    func configuration() -> NEVPNProtocolIKEv2 {
        let config = NEVPNProtocolIKEv2()
        config.serverAddress = host
        config.remoteIdentifier = host
        config.username = user
        config.authenticationMethod = .none
        config.useExtendedAuthentication = true
        config.disableRedirect = true
        config.includeAllNetworks = true
        config.excludeLocalNetworks = false
        config.disconnectOnSleep = false
        return config
    }

    static func read(_ config: NEVPNProtocol?, name: String?, automatic: Bool) throws -> Account? {
        if config == nil && !automatic && ((name ?? "").isEmpty || name == serviceName) { return nil }
        guard name == serviceName, !automatic, let c = config as? NEVPNProtocolIKEv2,
              let host = c.serverAddress, let user = c.username, c.remoteIdentifier == host,
              c.authenticationMethod == .none, c.useExtendedAuthentication, c.disableRedirect,
              c.includeAllNetworks, !c.excludeLocalNetworks, !c.disconnectOnSleep,
              c.passwordReference == nil, c.sharedSecretReference == nil,
              c.identityReference == nil, c.identityData == nil, c.identityDataPassword == nil,
              c.localIdentifier == nil, c.proxySettings == nil,
              c.serverCertificateCommonName == nil, c.serverCertificateIssuerCommonName == nil
        else { throw VPNProblem.differentProfile }
        if #available(macOS 15, *), c.ppkConfiguration != nil { throw VPNProblem.differentProfile }
        return try Account(host: host, user: user)
    }
}

struct Snapshot: Equatable {
    let account: Account?
    let enabled: Bool
    let status: NEVPNStatus

    var idle: Bool { status == .disconnected || status == .invalid }
    var canStop: Bool {
        account != nil && (status == .connected || status == .connecting || status == .reasserting)
    }
}

@MainActor protocol PersonalStore: AnyObject {
    func load() async throws -> Snapshot
    func install(_ account: Account) async throws
    func remove() async throws
    func connect(_ account: Account, password: String) throws
    func disconnectError() async -> NSError?
    func stop()
}

@MainActor final class SystemVPN: PersonalStore {
    private let manager: NEVPNManager

    init?() {
        guard getuid() != 0, authorizedApp() else { return nil }
        manager = NEVPNManager.shared()
    }

    func load() async throws -> Snapshot {
        try await manager.loadFromPreferences()
        let account = try Account.read(manager.protocolConfiguration, name: manager.localizedDescription,
                                       automatic: manager.isOnDemandEnabled || !(manager.onDemandRules ?? []).isEmpty)
        return Snapshot(account: account, enabled: manager.isEnabled, status: manager.connection.status)
    }

    func install(_ account: Account) async throws {
        manager.protocolConfiguration = account.configuration()
        manager.localizedDescription = serviceName
        manager.isOnDemandEnabled = false
        manager.isEnabled = true
        try await manager.saveToPreferences()
    }

    func remove() async throws { try await manager.removeFromPreferences() }

    func connect(_ account: Account, password: String) throws {
        try manager.connection.startVPNTunnel(options: [
            NEVPNConnectionStartOptionUsername: account.user as NSString,
            NEVPNConnectionStartOptionPassword: password as NSString
        ])
    }

    func stop() { manager.connection.stopVPNTunnel() }

    func disconnectError() async -> NSError? {
        do {
            try await manager.connection.fetchLastDisconnectError()
            return nil
        } catch {
            return error as NSError
        }
    }
}

enum Operation { case save(Account), connect, disconnect, remove }

@MainActor final class PersonalSession {
    private let store: PersonalStore
    private var busy = false
    init(_ store: PersonalStore) { self.store = store }

    // Only an explicit manual start can arm this. A path change or wake by
    // itself never grants permission, nor does observing an existing tunnel.
    private struct Retry {
        enum Phase { case starting, connected, waiting }
        let account: Account
        let password: String
        var phase = Phase.starting
    }
    private var retry: Retry?
    private var revision = 0
    private var online = false
    private var asleep = false
    var retryEnabled: Bool { retry != nil }
    var shouldMonitor: Bool { retryEnabled && retry?.phase != .starting && !asleep }
    var waiting: Bool { retry?.phase == .waiting }
    var retryTicket: Int? { waiting && online && !asleep ? revision : nil }

    func cancelRetry() {
        retry = nil
        revision += 1
    }

    func pathChanged(available: Bool) {
        online = available
        revision += 1
    }

    func sleeping(_ value: Bool) {
        asleep = value
        online = false
        revision += 1
    }

    func statusChanged(_ status: NEVPNStatus?) {
        if status == .disconnecting || status == .invalid {
            cancelRetry()
            return
        }
        // Invalidate pending checks even if the next snapshot looks identical.
        if waiting { revision += 1 }
    }

    private func observe(_ snapshot: Snapshot, initial: Bool = false) {
        guard retryEnabled else { return }
        guard snapshot.enabled, snapshot.account == retry?.account else { return cancelRetry() }
        switch snapshot.status {
        case .connected where !waiting:
            retry?.phase = .connected
        case .connecting where retry?.phase == .starting, .reasserting where !waiting:
            break
        case .disconnected where initial:
            // The start request may return before macOS reports .connecting.
            break
        case .disconnected where retry?.phase == .connected || waiting:
            retry?.phase = .waiting
        default:
            cancelRetry()
        }
    }

    func refresh(retryTicket ticket: Int? = nil) async throws -> Snapshot {
        guard !busy else { throw VPNProblem.busy }
        busy = true
        defer { busy = false }
        do {
            let snapshot = try await store.load()
            observe(snapshot)
            guard waiting, !asleep else { return snapshot }
            // Require the OS to identify the loss. A normal stop, unknown
            // cause, login failure or certificate problem must stay stopped.
            guard let error = await store.disconnectError(), error.domain == NEVPNConnectionErrorDomain,
                  let code = NEVPNConnectionError(rawValue: error.code),
                  [NEVPNConnectionError.overslept, .noNetworkAvailable, .unrecoverableNetworkChange].contains(code)
            else {
                cancelRetry()
                return snapshot
            }
            guard let ticket, ticket == retryTicket else { return snapshot }
            let current = try await store.load()
            guard current == snapshot else { throw VPNProblem.changed }
            guard ticket == retryTicket, let permitted = retry else { return current }
            // No suspension between the final checks, consuming the single
            // attempt and starting it. A failed start cannot create a loop.
            cancelRetry()
            try store.connect(permitted.account, password: permitted.password)
            let after = try await store.load()
            guard after.account == current.account, after.enabled else { throw VPNProblem.changed }
            return after
        } catch {
            cancelRetry()
            throw error
        }
    }

    // Every command is bound to the exact profile the user just reviewed.
    // The password is supplied only at connect time, never serialized.
    func apply(_ action: Operation, reviewed: Snapshot, password: String? = nil,
               retryOnce: Bool = false) async throws -> Snapshot {
        cancelRetry()
        guard !busy else { throw VPNProblem.busy }
        busy = true
        defer { busy = false }
        let consent = revision
        let current = try await store.load()
        guard current == reviewed else { throw VPNProblem.changed }
        switch action {
        case .save(let account):
            guard current.idle else { throw VPNProblem.busy }
            try await store.install(account)
            let after = try await store.load()
            guard after.account == account, after.enabled else { throw VPNProblem.changed }
            return after
        case .connect:
            guard let account = current.account, current.enabled, current.status == .disconnected,
                  !asleep, consent == revision
            else { throw VPNProblem.inactive }
            guard let secret = password, (1...1024).contains(secret.utf8.count), !secret.contains("\0")
            else { throw VPNProblem.invalidPassword }
            try store.connect(account, password: secret)
            let after = try await store.load()
            guard after.account == account, after.enabled else { throw VPNProblem.changed }
            if retryOnce && consent == revision {
                retry = Retry(account: account, password: secret)
                observe(after, initial: true)
            }
            return after
        case .disconnect:
            guard current.canStop else { throw VPNProblem.inactive }
            store.stop()
        case .remove:
            guard current.account != nil, current.idle else { throw VPNProblem.busy }
            try await store.remove()
        }
        let after = try await store.load()
        if case .remove = action {
            guard after.account == nil else { throw VPNProblem.changed }
        } else if after.account != current.account {
            throw VPNProblem.changed
        }
        return after
    }
}
