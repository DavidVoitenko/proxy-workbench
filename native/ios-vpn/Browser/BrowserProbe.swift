// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
#if DEBUG && targetEnvironment(simulator)
import WebKit

extension BrowserSession {
    func simulatorSetup(_ args: [String]) {
        snapshot = true
        guard let i = args.firstIndex(of: "--probe"), args.indices.contains(i + 2),
              let proxyPort = UInt16(args[i + 1]), proxyPort > 1024,
              let trapPort = UInt16(args[i + 2]), trapPort > 1024 else { return }
        model.seedSnapshotState("home-on")
        model.selectedTab = .browser
        probe = BrowserProbe(session: self, trapPort: trapPort)
        resume(BrowserProxy(port: proxyPort), country: nil)
        visit(URL(string: "http://probe.invalid/")!)
    }
}

@MainActor
final class BrowserProbe {
    private weak var session: BrowserSession?
    private let trapPort: UInt16
    private var stopped = false
    private let folder = URL.documentsDirectory

    init(session: BrowserSession, trapPort: UInt16) {
        self.session = session
        self.trapPort = trapPort
    }

    private func signal(_ name: String) {
        try? Data("ok".utf8).write(to: folder.appendingPathComponent(name), options: .atomic)
    }

    func finished(_ view: WKWebView) {
        guard !stopped else { signal("probe-failure"); return }
        Task {
            let code = """
            document.title === 'Workbench proxy test' &&
            typeof window.RTCPeerConnection === 'undefined' &&
            typeof window.webkitRTCPeerConnection === 'undefined' &&
            window.frameProtected === true && window.viaProxy === true
            """
            guard let ok = try? await view.evaluateJavaScript(code) as? Bool, ok else {
                signal("probe-failure")
                return
            }
            signal("probe-loaded")
            let deadline = ContinuousClock.now + .seconds(60)
            while ContinuousClock.now < deadline {
                if FileManager.default.fileExists(atPath: folder.appendingPathComponent("probe-stop").path) {
                    stopped = true
                    let trap = "http://127.0.0.1:\(trapPort)/direct"
                    guard BrowserAddress.parse(trap) == nil else { signal("probe-failure"); return }
                    let fetch = "return await fetch('\(trap)').then(() => false, () => true)"
                    guard let blocked = try? await view.callAsyncJavaScript(fetch, arguments: [:], in: nil, contentWorld: .page) as? Bool,
                          blocked else { signal("probe-failure"); return }
                    session?.visit(URL(string: "http://probe.invalid/after-stop")!)
                    return
                }
                do { try await Task.sleep(for: .milliseconds(100)) } catch { return }
            }
            signal("probe-failure")
        }
    }

    func failed() {
        signal(stopped ? "probe-blocked" : "probe-failure")
    }
}
#endif
