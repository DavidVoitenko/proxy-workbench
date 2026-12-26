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
        let proxy = BrowserProxy(port: proxyPort)
        let check = BrowserProbe(session: self, proxy: proxy, trapPort: trapPort)
        probe = check
        address = "http://probe.invalid/"
        submit()
        guard web == nil, !ready, tab.url?.host == "probe.invalid" else {
            check.failed("waiting")
            return
        }
        resume(proxy, country: nil)
    }
}

@MainActor
final class BrowserProbe {
    private weak var session: BrowserSession?
    private let proxy: BrowserProxy
    private let trapPort: UInt16
    private enum Step { case initial, restored, filtered, unfiltered, privateTab, returned, stopped }
    private var step = Step.initial
    private let folder = URL.documentsDirectory

    init(session: BrowserSession, proxy: BrowserProxy, trapPort: UInt16) {
        self.session = session
        self.proxy = proxy
        self.trapPort = trapPort
    }

    private func signal(_ name: String) {
        try? Data("ok".utf8).write(to: folder.appendingPathComponent(name), options: .atomic)
    }

    private func blocksLoopback(_ view: WKWebView) async -> Bool {
        let trap = "http://127.0.0.1:\(trapPort)/direct"
        guard BrowserAddress.parse(trap) == nil else { return false }
        // A CORS error must not be mistaken for a blocked network request.
        let fetch = "return await fetch('\(trap)', {mode: 'no-cors', cache: 'no-store'}).then(() => false, () => true)"
        return (try? await view.callAsyncJavaScript(fetch, arguments: [:], in: nil, contentWorld: .page) as? Bool) == true
    }

    func finished(_ view: WKWebView) {
        guard step != .stopped else { signal("probe-failure"); return }
        Task {
            let code = """
            document.title === 'Workbench proxy test' &&
            typeof window.RTCPeerConnection === 'undefined' &&
            typeof window.webkitRTCPeerConnection === 'undefined' &&
            window.frameProtected === true && window.viaProxy === true
            """
            guard let ok = try? await view.evaluateJavaScript(code) as? Bool, ok,
                  let session, view === session.web, let url = view.url, url == session.tab.url,
                  view.configuration.websiteDataStore.proxyConfigurations.count == 1,
                  view.configuration.websiteDataStore.proxyConfigurations.first?.allowFailover == false,
                  view.configuration.websiteDataStore.isPersistent != session.tab.isPrivate else {
                signal("probe-failure-content-\(step)")
                return
            }
            switch step {
            case .initial:
                guard await blocksLoopback(view) else { failed("direct-while-connected"); return }
                step = .restored
                session.suspend()
                guard !session.ready, session.web == nil, session.tab.url == url else {
                    failed("suspend")
                    return
                }
                session.resume(proxy, country: nil)
                return
            case .restored:
                guard !session.preferences.blockAds else { failed("default-filter"); return }
                step = .filtered
                session.setAds(true)
                return
            case .filtered:
                guard session.preferences.blockAds else { failed("enable-filter"); return }
                step = .unfiltered
                session.setAds(false)
                return
            case .unfiltered:
                guard !session.preferences.blockAds else { failed("disable-filter"); return }
                step = .privateTab
                session.bookmark(url)
                guard session.isBookmarked else { failed("bookmark"); return }
                session.newTab(isPrivate: true)
                session.visit(url)
                return
            case .privateTab:
                guard session.tab.isPrivate else { failed("private"); return }
                step = .returned
                session.close(session.tab.id)
                return
            case .returned:
                guard !session.tab.isPrivate, session.isBookmarked else { failed("return"); return }
                session.bookmark(url)
            case .stopped:
                signal("probe-failure")
                return
            }
            signal("probe-loaded")
            let deadline = ContinuousClock.now + .seconds(60)
            while ContinuousClock.now < deadline {
                if FileManager.default.fileExists(atPath: folder.appendingPathComponent("probe-stop").path) {
                    guard await blocksLoopback(view) else { failed("direct-after-stop"); return }
                    step = .stopped
                    session.visit(URL(string: "http://probe.invalid/after-stop")!)
                    return
                }
                do { try await Task.sleep(for: .milliseconds(100)) } catch { return }
            }
            signal("probe-failure")
        }
    }

    func failed(_ stage: String) {
        let blocked = step == .stopped && stage.hasPrefix("navigation-") &&
            session?.web == nil && session?.tab.url?.path == "/after-stop"
        signal(blocked ? "probe-blocked" : "probe-failure-\(step)-\(stage)")
    }
}
#endif
