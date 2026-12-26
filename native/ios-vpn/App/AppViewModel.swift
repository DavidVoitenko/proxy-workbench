// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import SwiftUI

public enum AppTab: String, CaseIterable, Identifiable, Sendable {
    case home
    case countries
    #if BROWSER
    case browser
    #endif
    case more

    public var id: String { rawValue }

    public var titleKey: String {
        switch self {
        case .home: return "face_home"
        case .countries: return "face_countries"
        #if BROWSER
        case .browser: return "browser_title"
        #endif
        case .more: return "ios_tab_more"
        }
    }

    public var systemImage: String {
        switch self {
        case .home: return "house.fill"
        case .countries: return "globe"
        #if BROWSER
        case .browser: return "safari.fill"
        #endif
        case .more: return "ellipsis"
        }
    }
}

@MainActor
public final class AppViewModel: ObservableObject {
    @Published public var selectedTab: AppTab = .home
    @Published public var settings: AppSettings
    @Published public var ownServers: [ServerNode]
    @Published public var subscriptions: [SubscriptionEntry]
    @Published public var publicServers: [ServerNode] = []
    @Published public var countries: [CountrySummary] = []
    @Published public var lastUpdated: Date?
    @Published public var connectionState: ConnectionState = .disconnected
    @Published public var showOwnServerSheet = false
    @Published public var showPublicConsentSheet = false
    @Published public var showSafetySheet = false
    @Published public var showHowItWorksSheet = false
    @Published public var showLicensesSheet = false
    @Published public var statusBanner: String?
    @Published public var searchQuery = ""
    @Published public var sortOrder: CountrySortOrder = .speed
    @Published public var elapsedSeconds: Int = 0
    @Published public var isRefreshingLists = false

    private let store: EncryptedStore
    let manager: any ClientConnection
    #if BROWSER
    lazy var browser = BrowserSession(model: self)
    var pendingImport: String?
    #endif
    private let catalog: FreshCatalogClient
    private var connectTask: Task<Void, Never>?
    private var refreshTask: Task<Void, Never>?
    private var pauseTask: Task<Void, Never>?
    private var requestID = UUID()
    private var timerTask: Task<Void, Never>?

    #if targetEnvironment(simulator)
    public convenience init(store: EncryptedStore = .defaultStore(), core: any Core = StubCore(),
                            vpnController: any VPNManagerControlling = StubVPNManagerController(),
                            catalog: FreshCatalogClient = FreshCatalogClient()) {
        self.init(store: store, manager: ConnectionManager(core: core, vpnController: vpnController), catalog: catalog)
    }
    #endif

    init(store: EncryptedStore = .defaultStore(), manager: any ClientConnection,
         catalog: FreshCatalogClient = FreshCatalogClient()) {
        self.store = store
        self.settings = store.loadSettings()
        self.ownServers = store.loadOwnServers()
        self.subscriptions = store.loadSubscriptions()
        self.manager = manager
        self.catalog = catalog
    }

    deinit {
        timerTask?.cancel()
        refreshTask?.cancel()
        connectTask?.cancel()
        pauseTask?.cancel()
    }

    public var preferredColorScheme: ColorScheme? {
        switch settings.theme {
        case .dark: return .dark
        case .light: return .light
        case .system: return nil
        }
    }

    public var filteredCountries: [CountrySummary] {
        let query = searchQuery.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let base = countries.filter { item in
            guard !query.isEmpty else { return true }
            let name = L10n.countryName(for: item.code).lowercased()
            return name.contains(query) || item.code.lowercased().contains(query)
        }
        switch sortOrder {
        case .speed:
            return base.sorted {
                let l = $0.medianMs > 0 ? $0.medianMs : Int.max
                let r = $1.medianMs > 0 ? $1.medianMs : Int.max
                return l == r ? $0.code < $1.code : l < r
            }
        case .name:
            return base.sorted { L10n.countryName(for: $0.code) < L10n.countryName(for: $1.code) }
        case .many:
            return base.sorted { $0.listedCount == $1.listedCount ? $0.code < $1.code : $0.listedCount > $1.listedCount }
        case .region:
            return base.sorted {
                if $0.region != $1.region { return $0.region.rawValue < $1.region.rawValue }
                return L10n.countryName(for: $0.code) < L10n.countryName(for: $1.code)
            }
        }
    }

    public func toggleConnection() {
        #if BROWSER
        if case .failed = connectionState { disconnect(); return }
        #endif
        if connectionState.isConnected || connectionState.isBusy {
            disconnect()
        } else if !ownServers.isEmpty || settings.allowPublicServers {
            beginConnection()
        } else {
            showPublicConsentSheet = true
        }
    }

    public func acceptPublicServersAndConnect() {
        showPublicConsentSheet = false
        settings.allowPublicServers = true
        persistSettings()
        beginConnection()
    }

    public func declinePublicServersConsent() { showPublicConsentSheet = false }

    private func disconnect() {
        #if BROWSER
        browser.suspend()
        #endif
        requestID = UUID()
        connectTask?.cancel()
        pauseTask?.cancel()
        stopTimer()
        connectionState = .disconnected
        // Explicit disconnect must also stop automatic restarts.
        settings.alwaysOnDemand = false
        persistSettings()
        let previous = connectTask
        connectTask = Task {
            await previous?.value
            await manager.disconnect()
        }
    }

    func beginConnection(excludeCurrent: Bool = false) {
        #if BROWSER
        browser.suspend()
        #endif
        pauseTask?.cancel()
        let id = UUID()
        requestID = id
        let previous = connectTask
        previous?.cancel()
        stopTimer()
        connectionState = .findingServer(checked: 0, total: 0)
        connectTask = Task {
            await previous?.value
            guard id == requestID, !Task.isCancelled else { return }
            await connectNow(excludeCurrent: excludeCurrent)
        }
    }

    public func connectNow(excludeCurrent: Bool = false) async {
        let id = requestID
        statusBanner = nil
        #if BROWSER
        await browser.core?.stop()
        if !excludeCurrent { await (manager as? ConnectionManager)?.resetSessionFailures() }
        guard id == requestID, !Task.isCancelled else { return }
        let country = browser.requestedCountry
        #else
        let country = settings.selectedCountryCode
        #endif
        if settings.allowPublicServers && publicServers.isEmpty && ownServers.isEmpty {
            await refreshCatalog()
        }
        if settings.allowPublicServers, let code = country,
           !publicServers.contains(where: { $0.countryCode == code }),
           let urls = FreshCatalogClient.countryListURLs(for: code),
           let extra = try? await catalog.loadServerList(consent: true, urls: urls),
           settings.allowPublicServers, id == requestID {
            publicServers = Array((extra.filter { $0.countryCode == code } + publicServers).prefix(ShareLinkParser.maxServers))
        }
        guard !Task.isCancelled, id == requestID else { return }
        var updated = settings
        #if BROWSER
        updated.selectedCountryCode = country
        #endif
        #if targetEnvironment(simulator) || BROWSER
        let progress = Task {
            while !Task.isCancelled {
                let state = await manager.currentState()
                if id == requestID, state.isBusy, !Task.isCancelled { connectionState = state }
                do { try await Task.sleep(nanoseconds: 100_000_000) } catch { break }
            }
        }
        defer { progress.cancel() }
        #endif
        let event = await manager.connect(ownServers: ownServers, publicServers: publicServers,
                                          settings: &updated, excludeCurrent: excludeCurrent)
        guard !Task.isCancelled, id == requestID else { return }
        settings.bannedServerIDs.formUnion(event.newlyBannedIDs)
        settings.bannedPlaces.formUnion(event.newlyBannedPlaces)
        persistSettings()
        connectionState = event.state
        if event.state.isConnected { startTimer() } else { stopTimer() }
        #if BROWSER
        if event.state.isConnected, let endpoint = await browser.core?.verified,
           id == requestID, !Task.isCancelled {
            browser.resume(endpoint, country: country)
        }
        #endif
    }

    func observeSystemTunnel() async {
        var previous: ActiveSession?
        var tick = Date()
        while !Task.isCancelled {
            let id = requestID
            let state = await manager.currentState()
            if !Task.isCancelled, id == requestID {
                switch state {
                case .connected(var session):
                    let now = Date()
                    if let prior = previous, prior.connectedAt == session.connectedAt {
                        let time = max(0.1, now.timeIntervalSince(tick))
                        let rx = max(0, Double(session.traffic.rxBytes) - Double(prior.traffic.rxBytes)) / time
                        let tx = max(0, Double(session.traffic.txBytes) - Double(prior.traffic.txBytes)) / time
                        session.traffic = TrafficSnapshot(rxBytes: session.traffic.rxBytes, txBytes: session.traffic.txBytes,
                                                          rxBps: rx, txBps: tx,
                                                          samples: Array((prior.traffic.samples + [rx + tx]).suffix(32)))
                    }
                    tick = now
                    previous = session
                    elapsedSeconds = max(0, Int(now.timeIntervalSince(session.connectedAt)))
                    connectionState = .connected(session)
                case .disconnected:
                    if connectionState.isConnected || previous != nil {
                        connectionState = .failed(reason: "tunnel_stopped")
                        previous = nil
                    }
                default: connectionState = state
                }
            }
            do { try await Task.sleep(nanoseconds: 1_000_000_000) } catch { break }
        }
    }

    public func selectCountry(_ code: String?) {
        settings.selectedCountryCode = code
        settings.pinnedServerID = nil
        persistSettings()
        selectedTab = .home
        #if BROWSER
        if connectionState.isConnected || connectionState.isBusy { beginConnection() }
        #else
        if connectionState.isConnected { beginConnection() }
        #endif
    }

    public func switchServer() { beginConnection(excludeCurrent: true) }

    public func pause(minutes: Int = 15) {
        guard !settings.killSwitchEnabled && !settings.alwaysOnDemand else {
            statusBanner = L10n.t("ios_kill_switch_pause_blocked")
            return
        }
        disconnect()
        let duration = min(max(minutes, 1), 240) * 60
        connectionState = .paused(until: Date().addingTimeInterval(TimeInterval(duration)))
        pauseTask = Task { [weak self] in
            do { try await Task.sleep(nanoseconds: UInt64(duration) * 1_000_000_000) } catch { return }
            self?.beginConnection()
        }
    }

    public func importText(_ rawText: String, connectImmediately: Bool = false) -> Bool {
        let parsed = ShareLinkParser.parse(rawText, origin: .own)
        var changed = false
        #if BROWSER
        let existing = Set(ownServers.map(\.id))
        guard ownServers.count + parsed.servers.filter({ !existing.contains($0.id) }).count <= ShareLinkParser.maxServers,
              subscriptions.count + parsed.subscriptionURLs.filter({ url in !subscriptions.contains { $0.url == url } }).count <= ShareLinkParser.maxSubscriptions else {
            statusBanner = L10n.t("error_too_many")
            return false
        }
        #endif

        if !parsed.servers.isEmpty {
            var existingIDs = Set(ownServers.map(\.id))
            for server in parsed.servers where existingIDs.insert(server.id).inserted {
                ownServers.insert(server, at: 0)
                changed = true
            }
            try? store.saveOwnServers(ownServers)
            statusBanner = L10n.t("face_found", "\(parsed.servers.count)")
        }

        if !parsed.subscriptionURLs.isEmpty {
            for url in parsed.subscriptionURLs where !subscriptions.contains(where: { $0.url == url }) {
                subscriptions.append(SubscriptionEntry(url: url, lastUpdated: Date(), serverCount: 0))
                changed = true
            }
            try? store.saveSubscriptions(subscriptions)
            if parsed.servers.isEmpty {
                statusBanner = L10n.t("ios_subscription_added")
            }
        }

        if !changed && parsed.servers.isEmpty && parsed.subscriptionURLs.isEmpty {
            statusBanner = L10n.t("error_key")
            return false
        }

        if connectImmediately, let first = parsed.servers.first {
            settings.selectedCountryCode = nil
            #if BROWSER
            settings.pinnedServerID = first.id
            persistSettings()
            #else
            pinServer(first)
            #endif
            selectedTab = .home
            showOwnServerSheet = false
            beginConnection()
        }
        return true
    }

    public func pinServer(_ server: ServerNode?) {
        settings.pinnedServerID = server?.id
        #if BROWSER
        if server != nil { settings.selectedCountryCode = nil }
        if connectionState.isConnected || connectionState.isBusy { beginConnection() }
        #endif
        persistSettings()
    }

    public func deleteServer(_ server: ServerNode) {
        #if BROWSER
        if connectionState.activeServer?.id == server.id || connectionState.isBusy { disconnect() }
        #endif
        ownServers.removeAll { $0.id == server.id }
        if settings.pinnedServerID == server.id {
            settings.pinnedServerID = nil
            persistSettings()
        }
        try? store.saveOwnServers(ownServers)
    }

    public func deleteSubscription(_ entry: SubscriptionEntry) {
        subscriptions.removeAll { $0.id == entry.id }
        try? store.saveSubscriptions(subscriptions)
    }

    public func refreshSubscription(_ entry: SubscriptionEntry) async {
        isRefreshingLists = true
        defer { isRefreshingLists = false }
        do {
            let nodes = try await catalog.loadSubscription(url: entry.url)
            var existingIDs = Set(ownServers.map(\.id))
            for server in nodes where existingIDs.insert(server.id).inserted {
                #if BROWSER
                guard ownServers.count < ShareLinkParser.maxServers else { break }
                #endif
                ownServers.insert(server, at: 0)
            }
            try? store.saveOwnServers(ownServers)
            if let idx = subscriptions.firstIndex(where: { $0.id == entry.id }) {
                subscriptions[idx].lastUpdated = Date()
                subscriptions[idx].serverCount = nodes.count
                try? store.saveSubscriptions(subscriptions)
            }
            statusBanner = L10n.t("phone_lists_done")
        } catch {
            statusBanner = L10n.t("error_no_network")
        }
    }

    public func setAlwaysOnDemand(_ enabled: Bool) {
        settings.alwaysOnDemand = enabled
        persistSettings()
        applyProtection()
    }

    public func setKillSwitch(_ enabled: Bool) {
        settings.killSwitchEnabled = enabled
        persistSettings()
        applyProtection()
    }

    @Published public private(set) var applyingProtection = false

    private func applyProtection() {
        let requested = settings
        applyingProtection = true
        Task {
            defer { applyingProtection = false }
            if !(await manager.applySettings(requested)) {
                statusBanner = L10n.t("error_generic")
            }
        }
    }

    public func setAllowPublicServers(_ enabled: Bool) {
        settings.allowPublicServers = enabled
        persistSettings()
        refreshTask?.cancel()
        if enabled {
            refreshTask = Task { await refreshCatalog() }
        } else {
            countries = []
            publicServers = []
            lastUpdated = nil
            #if BROWSER
            if case .failed = connectionState { disconnect(); return }
            #endif
            if connectionState.activeServer?.origin.isStranger == true || connectionState.isBusy {
                disconnect()
            } else if connectionState.isConnected {
                beginConnection()
            } else {
                applyProtection()
            }
        }
    }

    public func setTheme(_ theme: ThemeChoice) {
        settings.theme = theme
        persistSettings()
    }

    public func refreshCatalog() async {
        guard settings.allowPublicServers else { return }
        isRefreshingLists = true
        defer { isRefreshingLists = false }
        do {
            let summary = try await catalog.loadSummary(consent: settings.allowPublicServers)
            guard settings.allowPublicServers, !Task.isCancelled else { return }
            let nodes = try await catalog.loadServerList(consent: settings.allowPublicServers)
            guard settings.allowPublicServers, !Task.isCancelled else { return }
            countries = summary.countries
            lastUpdated = summary.checkedAt ?? Date()
            publicServers = nodes
            statusBanner = L10n.t("phone_lists_done")
        } catch {
            statusBanner = L10n.t("error_no_network")
        }
    }

    #if DEBUG && targetEnvironment(simulator)
    public func seedSnapshotState(_ stateName: String) {
        seedDefaultCatalogIfEmpty()
        switch stateName {
        case "connecting":
            connectionState = .findingServer(checked: 0, total: 0)
        case "failed":
            connectionState = .failed(reason: "no_server_answered")
        case "offline":
            connectionState = .failed(reason: "offline")
        case "switched":
            settings.allowPublicServers = true
            let server = publicServers[2]
            connectionState = .connected(ActiveSession(server: server, verifiedExitCountry: server.countryCode,
                                                       verifiedExitIP: "203.0.113.8", certificatesVerified: true))
        case "home-on":
            let node = publicServers.first(where: { $0.countryCode == "US" }) ?? ServerNode(
                proto: .vless,
                title: "United States",
                host: "us.example.org",
                port: 443,
                countryCode: "US",
                delayMs: 145,
                origin: .publicList
            )
            settings.allowPublicServers = true
            elapsedSeconds = 28
            connectionState = .connected(ActiveSession(
                server: node,
                verifiedExitCountry: "US",
                verifiedExitIP: "198.51.100.42",
                certificatesVerified: true,
                connectedAt: Date().addingTimeInterval(-28),
                traffic: TrafficSnapshot(
                    rxBytes: 44 * 1024 * 1024,
                    txBytes: 3 * 1024 * 1024,
                    rxBps: 18_000_000.0 / 8.0,
                    txBps: 100_000.0 / 8.0,
                    samples: [0.08, 0.08, 0.09, 0.08, 0.08, 0.09, 0.08, 0.09, 0.08, 0.10, 0.18, 0.92]
                )
            ))
            selectedTab = .home
        case "countries":
            settings.allowPublicServers = true
            settings.selectedCountryCode = "US"
            connectionState = .connected(ActiveSession(
                server: publicServers.first!,
                verifiedExitCountry: "US",
                verifiedExitIP: "198.51.100.42",
                certificatesVerified: true,
                connectedAt: Date().addingTimeInterval(-28)
            ))
            selectedTab = .countries
        case "own":
            selectedTab = .more
            showOwnServerSheet = true
        case "more":
            selectedTab = .more
        case "interactive":
            publicServers.remove(at: 1)
            settings.allowPublicServers = true
            connectionState = .disconnected
        case "light":
            settings.theme = .light
            selectedTab = .home
        default:
            connectionState = .disconnected
            selectedTab = .home
        }
    }

    private func seedDefaultCatalogIfEmpty() {
        guard countries.isEmpty else { return }
        countries = [
            CountrySummary(code: "US", workingCount: 3, listedCount: 642, medianMs: 145),
            CountrySummary(code: "CA", workingCount: 3, listedCount: 530, medianMs: 162),
            CountrySummary(code: "FR", workingCount: 3, listedCount: 463, medianMs: 188),
            CountrySummary(code: "DE", workingCount: 3, listedCount: 811, medianMs: 194),
            CountrySummary(code: "MX", workingCount: 1, listedCount: 62, medianMs: 220),
            CountrySummary(code: "AU", workingCount: 3, listedCount: 76, medianMs: 740),
        ]
        lastUpdated = Date()
        publicServers = [
            ServerNode(proto: .vless, title: "🇺🇸 United States 145 ms", host: "us1.example.org", port: 443, countryCode: "US", delayMs: 145, origin: .publicList),
            ServerNode(proto: .trojan, title: "🇺🇸 United States 180 ms", host: "us2.example.org", port: 443, countryCode: "US", delayMs: 180, origin: .publicList),
            ServerNode(proto: .vless, title: "🇨🇦 Canada 162 ms", host: "ca1.example.org", port: 443, countryCode: "CA", delayMs: 162, origin: .publicList),
            ServerNode(proto: .trojan, title: "🇫🇷 France 188 ms", host: "fr1.example.org", port: 443, countryCode: "FR", delayMs: 188, origin: .publicList),
            ServerNode(proto: .trojan, title: "🇩🇪 Germany 194 ms", host: "de1.example.org", port: 443, countryCode: "DE", delayMs: 194, origin: .publicList),
            ServerNode(proto: .trojan, title: "🇲🇽 Mexico 220 ms", host: "mx1.example.org", port: 443, countryCode: "MX", delayMs: 220, origin: .publicList),
            ServerNode(proto: .trojan, title: "🇦🇺 Australia 740 ms", host: "au1.example.org", port: 443, countryCode: "AU", delayMs: 740, origin: .publicList),
        ]
    }

    #endif

    #if BROWSER
    func relayFailed(_ reason: String) {
        if reason == "forged_certificate", let server = connectionState.activeServer {
            settings.bannedServerIDs.insert(server.id)
            settings.bannedPlaces.insert(server.placeKey)
            persistSettings()
        }
        beginConnection(excludeCurrent: true)
    }
    #endif

    private func persistSettings() {
        try? store.saveSettings(settings)
    }

    private func startTimer() {
        stopTimer()
        timerTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                guard !Task.isCancelled, let self else { break }
                if case .connected(let session) = self.connectionState {
                    self.elapsedSeconds = max(0, Int(Date().timeIntervalSince(session.connectedAt)))
                }
            }
        }
    }

    private func stopTimer() {
        timerTask?.cancel()
        timerTask = nil
        elapsedSeconds = 0
    }
}
