// Standalone executable for the build job. It never constructs SystemVPN.
import Foundation
import NetworkExtension

@MainActor private final class MemoryVPN: PersonalStore {
    var state = Snapshot(account: nil, enabled: false, status: .invalid)
    var calls: [String] = []
    var substitute: Account?
    var reason: NSError?
    var onReason: (() -> Void)?
    var onLoad: (() -> Void)?
    var failStart = false
    func disconnectError() async -> NSError? {
        onReason?()
        return reason
    }
    func load() async throws -> Snapshot {
        onLoad?()
        return state
    }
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
        if failStart { throw VPNProblem.inactive }
        state = Snapshot(account: account, enabled: true, status: .connecting)
    }
    func stop() {
        calls.append("stop")
        state = Snapshot(account: state.account, enabled: true, status: .disconnected)
    }
}

@main private struct OfflineChecks {
    @MainActor static func retries(_ account: Account, other: Account) async throws {
        func lost(_ code: NEVPNConnectionError) -> NSError {
            NSError(domain: NEVPNConnectionErrorDomain, code: code.rawValue)
        }
        let idle = Snapshot(account: account, enabled: true, status: .disconnected)
        let active = Snapshot(account: account, enabled: true, status: .connected)
        @MainActor func manual(optIn: Bool = true, connected: Bool = true) async throws -> (MemoryVPN, PersonalSession) {
            let store = MemoryVPN()
            let session = PersonalSession(store)
            store.state = idle
            _ = try await session.apply(.connect, reviewed: idle, password: "offline-only", retryOnce: optIn)
            if connected {
                store.state = active
                _ = try await session.refresh()
            }
            store.reason = lost(.unrecoverableNetworkChange)
            return (store, session)
        }

        for (optIn, connected) in [(false, true), (true, false)] {
            let (store, session) = try await manual(optIn: optIn, connected: connected)
            store.state = idle
            session.pathChanged(available: true)
            _ = try await session.refresh()
            precondition(!session.retryEnabled && store.calls == ["connect"])
        }

        for reason in [lost(.overslept), lost(.unrecoverableNetworkChange), lost(.noNetworkAvailable)] {
            let (store, session) = try await manual()
            session.pathChanged(available: true)
            store.state = Snapshot(account: account, enabled: true, status: .reasserting)
            _ = try await session.refresh()
            precondition(session.retryTicket == nil)
            session.sleeping(true)
            store.state = idle
            store.reason = reason
            _ = try await session.refresh()
            precondition(session.retryTicket == nil)
            session.pathChanged(available: false)
            session.sleeping(false)
            _ = try await session.refresh()
            precondition(session.waiting && session.retryTicket == nil)
            session.pathChanged(available: true)
            let stale = session.retryTicket!
            session.statusChanged(.disconnected)
            _ = try await session.refresh(retryTicket: stale)
            precondition(store.calls == ["connect"])
            let valid = session.retryTicket!
            let result = try await session.refresh(retryTicket: valid)
            precondition(result.status == .connecting && !session.retryEnabled)
            store.state = active
            _ = try await session.refresh()
            store.state = idle
            _ = try await session.refresh(retryTicket: valid)
            precondition(store.calls == ["connect", "connect"] && session.retryTicket == nil)
        }

        for reason in [nil, lost(.authenticationFailed), lost(.serverCertificateInvalid),
                       lost(.serverDisconnected), NSError(domain: "unrelated", code: 1)] {
            let (store, session) = try await manual()
            store.reason = reason
            store.state = idle
            session.pathChanged(available: true)
            _ = try await session.refresh()
            precondition(!session.retryEnabled && store.calls == ["connect"])
        }

        let (stopped, off) = try await manual()
        _ = try await off.apply(.disconnect, reviewed: active)
        off.sleeping(true)
        off.sleeping(false)
        off.pathChanged(available: true)
        _ = try await off.refresh()
        precondition(!off.retryEnabled && stopped.calls == ["connect", "stop"])

        let (external, cancelled) = try await manual()
        cancelled.statusChanged(.disconnecting)
        external.state = idle
        cancelled.pathChanged(available: true)
        _ = try await cancelled.refresh()
        precondition(!cancelled.retryEnabled && external.calls == ["connect"])

        for event in ["cancel", "path", "sleep", "profile", "disabled", "connected", "failure"] {
            let (store, session) = try await manual()
            session.pathChanged(available: true)
            store.state = idle
            _ = try await session.refresh()
            let ticket = session.retryTicket!
            // Deliver the event on the final preference load, after the
            // disconnect cause and before the synchronous start.
            store.onReason = {
                store.onLoad = {
                    switch event {
                    case "cancel": session.cancelRetry()
                    case "path": session.pathChanged(available: false)
                    case "sleep": session.sleeping(true)
                    case "profile": store.state = Snapshot(account: other, enabled: true, status: .disconnected)
                    case "disabled": store.state = Snapshot(account: account, enabled: false, status: .disconnected)
                    case "connected": store.state = active
                    default: store.failStart = true
                    }
                }
            }
            do {
                _ = try await session.refresh(retryTicket: ticket)
                precondition(["cancel", "path", "sleep"].contains(event))
            } catch VPNProblem.changed {
                precondition(["profile", "disabled", "connected"].contains(event))
            } catch VPNProblem.inactive {
                precondition(event == "failure")
            }
            store.onLoad = nil
            store.onReason = nil
            _ = try await session.refresh(retryTicket: ticket)
            precondition(session.retryTicket == nil)
            precondition(store.calls == (event == "failure" ? ["connect", "connect"] : ["connect"]))
        }
    }

    @MainActor static func main() async throws {
        let a = try Account(host: "First.Example.test", user: "fixture")
        let b = try Account(host: "other.example.test", user: "second")
        try await retries(a, other: b)
        do {
            _ = try Account.read(nil, name: "Other", automatic: false)
            fatalError("foreign name accepted as empty")
        } catch VPNProblem.differentProfile {}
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
