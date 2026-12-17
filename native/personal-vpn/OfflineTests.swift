// Standalone executable for the build job. It never constructs SystemVPN.
import Foundation
import NetworkExtension

@MainActor private final class MemoryVPN: PersonalStore {
    var state = Snapshot(account: nil, enabled: false, status: .invalid)
    var calls: [String] = []
    var pending = false
    var substitute: Account?
    func load() async throws -> Snapshot { state }
    func install(_ account: Account) async throws {
        calls.append("install")
        state = Snapshot(account: substitute ?? account, enabled: true, status: .disconnected)
    }
    func remove() async throws {
        calls.append("remove")
        state = Snapshot(account: nil, enabled: false, status: .invalid)
    }
    func connect(_ account: Account, password: String) throws {
        precondition(password == "offline-only" && account == state.account)
        calls.append("connect")
        state = Snapshot(account: account, enabled: true, status: .connecting)
    }
    func stop() {
        calls.append("stop")
        state = Snapshot(account: state.account, enabled: true, status: .disconnected)
    }
}

@main private struct OfflineChecks {
    @MainActor static func main() async throws {
        let a = try Account(host: "First.Example.test", user: "fixture")
        let b = try Account(host: "other.example.test", user: "second")
        for host in ["", "http://example.test", "a..b", "127.0.0.1", "x-.test", "-abc.test",
                     "host.test:500", "abc", "vpn.\u{202e}test", "example.test/\n", "a.test?x=1"] {
            precondition((try? Account(host: host, user: "test")) == nil)
        }
        let config = a.configuration()
        precondition(config.serverAddress == "first.example.test" && config.passwordReference == nil)
        let roundTrip = try Account.read(config, name: serviceName, automatic: false)
        precondition(roundTrip == a)
        for mutation: (NEVPNProtocolIKEv2) -> Void in [
            { $0.remoteIdentifier = "different.example.test" }, { $0.disableRedirect = false },
            { $0.includeAllNetworks = false }, { $0.useExtendedAuthentication = false },
            { $0.authenticationMethod = .sharedSecret }, { $0.proxySettings = NEProxySettings() }
        ] {
            let changed = a.configuration()
            mutation(changed)
            do {
                _ = try Account.read(changed, name: serviceName, automatic: false)
                fatalError("unexpected configuration accepted")
            } catch VPNProblem.differentProfile {}
        }
        for (name, automatic) in [("Other", false), (serviceName, true)] {
            do {
                _ = try Account.read(config, name: name, automatic: automatic)
                fatalError("unexpected owner accepted")
            } catch VPNProblem.differentProfile {}
        }
        let store = MemoryVPN()
        let session = PersonalSession(store)
        let empty = try await session.refresh()
        do {
            _ = try await session.apply(.connect, reviewed: empty, password: "offline-only")
            fatalError("unconfigured connect")
        } catch VPNProblem.inactive {}
        let installed = try await session.apply(.save(a), reviewed: empty)
        precondition(installed.account == a)
        do {
            _ = try await session.apply(.connect, reviewed: installed)
            fatalError("empty password")
        } catch VPNProblem.invalidPassword {}
        store.state = Snapshot(account: b, enabled: true, status: .disconnected)
        do {
            _ = try await session.apply(.connect, reviewed: installed, password: "offline-only")
            fatalError("stale confirmation")
        } catch VPNProblem.changed {}
        precondition(store.calls == ["install"])
        store.state = installed
        let connecting = try await session.apply(.connect, reviewed: installed, password: "offline-only")
        precondition(connecting.status == .connecting)
        for operation in [Operation.save(b), Operation.remove] {
            do {
                _ = try await session.apply(operation, reviewed: connecting)
                fatalError("changed active connection")
            } catch VPNProblem.busy {}
        }
        let stopped = try await session.apply(.disconnect, reviewed: connecting)
        let removed = try await session.apply(.remove, reviewed: stopped)
        precondition(removed.account == nil && store.calls == ["install", "connect", "stop", "remove"])
        store.substitute = b
        do {
            _ = try await session.apply(.save(a), reviewed: removed)
            fatalError("lost commit")
        } catch VPNProblem.changed {}
        print("PERSONAL_VPN_OFFLINE_OK")
    }
}
