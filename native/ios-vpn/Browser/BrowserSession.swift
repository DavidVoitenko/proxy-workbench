// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import WebKit

@MainActor
final class BrowserSession: NSObject, ObservableObject {
    unowned let model: AppViewModel
    var core: BrowserCore?
    private let store: any SecureKeyValueStore
    private var endpoint: BrowserProxy?
    private var route: String?
    private var privateStores: [UUID: WKWebsiteDataStore] = [:]
    private var privateCountries: [UUID: String] = [:]
    private var ruleList: WKContentRuleList?
    private var ruleTask: Task<Void, Never>?
    private var checking = false
    private var lastSiteCheck = Date()
    private var retryAfter: Date?
    @Published private(set) var preferences: BrowserPreferences
    @Published private(set) var tabs = [BrowserTab()]
    @Published private(set) var index = 0
    @Published private(set) var web: WKWebView?
    @Published var address = ""
    @Published var error: String?
    @Published var pendingDownload: URL?
    let download = BrowserDownload()

    #if DEBUG && targetEnvironment(simulator)
    var probe: BrowserProbe?
    var snapshot = false
    #endif

    init(model: AppViewModel) {
        self.model = model
        #if targetEnvironment(simulator)
        store = InMemorySecureStore()
        #else
        store = KeychainSecureStore(service: "org.proxyworkbench.browser.preferences")
        #endif
        preferences = BrowserPreferences.load(store)
        super.init()
        compileRules()
    }

    var tab: BrowserTab { tabs[index] }
    var siteCountry: String? {
        guard let host = tab.url?.host?.lowercased() else { return nil }
        return tab.isPrivate ? privateCountries[tab.id] : preferences.countries[host]
    }
    var requestedCountry: String? { country(for: tab.url) }
    var connectLabel: String {
        if case .failed = model.connectionState { return "disconnect" }
        return model.connectionState.isBusy ? "cancel" : "connect"
    }
    var ready: Bool { endpoint != nil && model.connectionState.isConnected }
    var isBookmarked: Bool { tab.url.map(preferences.bookmarks.contains) ?? false }

    private func country(for url: URL?) -> String? {
        if tab.isPrivate {
            return (url?.host?.lowercased() == tab.url?.host?.lowercased() ? privateCountries[tab.id] : nil)
                ?? model.settings.selectedCountryCode
        }
        return preferences.country(for: url, fallback: model.settings.selectedCountryCode)
    }

    func chooseCountry(_ code: String?) {
        guard let host = tab.url?.host?.lowercased() else { return }
        if tab.isPrivate {
            privateCountries[tab.id] = code
            objectWillChange.send()
        } else {
            guard code == nil || preferences.countries[host] != nil ||
                    preferences.countries.count < BrowserPreferences.maxEntries else {
                error = L10n.t("error_storage")
                return
            }
            preferences.countries[host] = code
            persist()
        }
        navigate()
    }

    func bookmark(_ url: URL) {
        if preferences.bookmarks.contains(url) {
            preferences.bookmarks.removeAll { $0 == url }
        } else if BrowserAddress.allowed(url), preferences.bookmarks.count < BrowserPreferences.maxEntries {
            preferences.bookmarks.insert(url, at: 0)
        } else {
            error = L10n.t("error_storage")
            return
        }
        persist()
    }

    private func persist() {
        do { try preferences.save(store) } catch { self.error = L10n.t("error_storage") }
    }

    func newTab(isPrivate: Bool) {
        guard tabs.count < 16 else { return }
        tabs.append(BrowserTab(isPrivate: isPrivate))
        select(tabs.count - 1)
    }

    func select(_ newIndex: Int) {
        guard tabs.indices.contains(newIndex), newIndex != index else { return }
        discardPage()
        index = newIndex
        navigate()
    }

    func close(_ id: UUID) {
        guard let i = tabs.firstIndex(where: { $0.id == id }) else { return }
        privateStores[id] = nil
        privateCountries[id] = nil
        let current = i == index
        if current { discardPage() }
        if tabs.count == 1 { tabs = [BrowserTab()] }
        else {
            if index > i || index == tabs.count - 1 { index -= 1 }
            tabs.remove(at: i)
        }
        if current { navigate() }
    }

    func submit() {
        guard let url = BrowserAddress.parse(address) else {
            error = L10n.t("error_generic")
            return
        }
        visit(url)
    }

    func visit(_ url: URL) {
        guard BrowserAddress.allowed(url) else { return }
        if tab.url?.host?.lowercased() != url.host?.lowercased() { privateCountries[tab.id] = nil }
        tabs[index].visit(url)
        navigate()
    }

    func back() {
        let host = tab.url?.host
        tabs[index].back()
        if tab.url?.host != host { privateCountries[tab.id] = nil }
        navigate()
    }

    func suspend() {
        endpoint = nil
        retryAfter = nil
        pendingDownload = nil
        download.cancel()
        discardPage()
    }

    private func discardPage() {
        web?.navigationDelegate = nil
        web?.uiDelegate = nil
        web?.stopLoading()
        web = nil
    }

    func resume(_ proxy: BrowserProxy, country: String?) {
        endpoint = proxy
        route = country
        lastSiteCheck = Date()
        navigate()
    }

    func navigate() {
        error = nil
        address = tab.url?.absoluteString ?? ""
        guard let url = tab.url else { return }
        if ready && route != requestedCountry {
            model.beginConnection()
            return
        }
        guard ready, let endpoint, let ruleList else { return }
        if web == nil {
            let store: WKWebsiteDataStore
            if tab.isPrivate {
                store = privateStores[tab.id] ?? .nonPersistent()
                privateStores[tab.id] = store
            } else {
                store = .default()
            }
            store.proxyConfigurations = [endpoint.configuration]
            let config = WKWebViewConfiguration()
            config.websiteDataStore = store
            config.preferences.javaScriptCanOpenWindowsAutomatically = false
            config.allowsAirPlayForMediaPlayback = false
            config.userContentController.addUserScript(WKUserScript(
                source: Self.privacyScript, injectionTime: .atDocumentStart, forMainFrameOnly: false, in: .page))
            config.userContentController.add(ruleList)
            let view = WKWebView(frame: .zero, configuration: config)
            view.allowsLinkPreview = false
            view.navigationDelegate = self
            view.uiDelegate = self
            web = view
        }
        web?.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 30))
    }

    // WebKit exposes no public switch for ICE or speculative DNS on iOS.
    static let privacyScript = """
    (() => {
      for (const name of ['RTCPeerConnection', 'webkitRTCPeerConnection', 'RTCIceCandidate', 'WebTransport']) {
        try { Object.defineProperty(window, name, {value: undefined, configurable: false, writable: false}) } catch {}
      }
      const meta = document.createElement('meta');
      meta.httpEquiv = 'x-dns-prefetch-control';
      meta.content = 'off';
      (document.head || document.documentElement)?.prepend(meta);
    })();
    """

    func setAds(_ enabled: Bool) {
        guard preferences.blockAds != enabled else { return }
        ruleTask?.cancel()
        preferences.blockAds = enabled
        persist()
        discardPage()
        compileRules()
    }

    private func compileRules() {
        ruleList = nil
        let ads = preferences.blockAds
        ruleTask = Task { [weak self] in
            let hosts = ["doubleclick.net", "googleadservices.com", "googlesyndication.com",
                         "google-analytics.com", "adservice.google.com", "googletagservices.com",
                         "amazon-adsystem.com", "adnxs.com", "scorecardresearch.com", "taboola.com", "outbrain.com"]
            let patterns = BrowserAddress.deviceFilters + (ads ? hosts.map {
                "^https?://([^/]+\\.)?" + $0.replacingOccurrences(of: ".", with: "\\.") + "/"
            } : [])
            let filters = patterns.map { ["trigger": ["url-filter": $0], "action": ["type": "block"]] }
            do {
                let rules = String(decoding: try JSONSerialization.data(withJSONObject: filters), as: UTF8.self)
                let list = try await WKContentRuleListStore.default().compileContentRuleList(
                    forIdentifier: ads ? "browser-ads-v2" : "browser-safe-v2", encodedContentRuleList: rules)
                guard !Task.isCancelled, let self else { return }
                self.ruleList = list
                self.navigate()
            } catch {
                guard !Task.isCancelled, let self else { return }
                if ads { self.setAds(false) }
                self.error = L10n.t("error_generic")
            }
        }
    }

    func saveFile(_ url: URL) {
        guard ready, let endpoint, route == country(for: url), BrowserAddress.allowed(url) else { return }
        download.start(url, proxy: endpoint)
    }

    // Foreground rechecks keep a live page intact unless the relay actually failed.
    func monitor() async {
        #if DEBUG && targetEnvironment(simulator)
        if snapshot { return }
        #endif
        while !Task.isCancelled {
            if ready {
                await checkRelay()
            } else if case .failed = model.connectionState {
                if let deadline = retryAfter, Date() >= deadline {
                    model.beginConnection()
                } else if retryAfter == nil {
                    retryAfter = Date().addingTimeInterval(10)
                }
            }
            do { try await Task.sleep(for: .seconds(ready ? 30 : 1)) } catch { return }
        }
    }

    func checkRelay() async {
        guard !checking, ready, let current = endpoint, let manager = model.manager as? ConnectionManager else { return }
        checking = true
        defer { checking = false }
        let sites = Date().timeIntervalSince(lastSiteCheck) >= 300
        let reason = await manager.recheck(expectedCountry: route, checkSites: sites)
        guard !Task.isCancelled, current == endpoint, ready else { return }
        if sites { lastSiteCheck = Date() }
        if let reason { model.relayFailed(reason) }
    }
}

extension BrowserSession: WKNavigationDelegate, WKUIDelegate {
    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if view === web, ready, action.targetFrame?.isMainFrame == false,
           ["about:blank", "about:srcdoc"].contains(action.request.url?.absoluteString ?? "") {
            decisionHandler(.allow)
            return
        }
        guard view === web, ready, let url = action.request.url, BrowserAddress.allowed(url) else {
            decisionHandler(.cancel)
            return
        }
        if action.targetFrame?.isMainFrame == false {
            if action.navigationType == .linkActivated {
                decisionHandler(.cancel)
                if action.request.httpMethod == "GET" { visit(url) }
            } else {
                decisionHandler(.allow)
            }
            return
        }
        if action.shouldPerformDownload {
            decisionHandler(.cancel)
            if route == country(for: url) { pendingDownload = url }
            else { visit(url) }
            return
        }
        // Reissue taps in this web view so universal links cannot launch another app.
        if action.targetFrame == nil || route != country(for: url) ||
            (action.navigationType == .linkActivated && action.request.httpMethod == "GET") {
            decisionHandler(.cancel)
            if action.request.httpMethod == "GET" { visit(url) }
            else { error = L10n.t("error_generic") }
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ view: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        guard view === web, ready, let url = response.response.url, BrowserAddress.allowed(url) else {
            decisionHandler(.cancel)
            return
        }
        guard response.isForMainFrame else { decisionHandler(.allow); return }
        if route != country(for: url) {
            decisionHandler(.cancel)
            visit(url)
            return
        }
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition")
        if !response.canShowMIMEType || disposition?.lowercased().hasPrefix("attachment") == true {
            decisionHandler(.cancel)
            pendingDownload = url
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ view: WKWebView, didCommit navigation: WKNavigation!) {
        guard view === web, let url = view.url, BrowserAddress.allowed(url) else { return }
        if tab.url?.host?.lowercased() != url.host?.lowercased() { privateCountries[tab.id] = nil }
        tabs[index].visit(url)
        address = url.absoluteString
        error = nil
    }

    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        #if DEBUG && targetEnvironment(simulator)
        if view === web { probe?.finished(view) }
        #endif
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        failed(view, error)
    }

    func webView(_ view: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        failed(view, error)
    }

    private func failed(_ view: WKWebView, _ failure: Error) {
        let ns = failure as NSError
        guard view === web, ready, ns.code != NSURLErrorCancelled,
              !(ns.domain == WKError.errorDomain && ns.code == 102) else { return }
        error = L10n.t("error_no_network")
        #if DEBUG && targetEnvironment(simulator)
        if let probe { probe.failed(); return }
        #endif
        Task { await checkRelay() }
    }

    func webViewWebContentProcessDidTerminate(_ view: WKWebView) {
        guard view === web, ready else { return }
        discardPage()
        error = L10n.t("error_generic")
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.deny)
    }
}
