// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import SwiftUI

public enum AppTab: String, CaseIterable, Identifiable, Sendable {
    case home
    case countries
    case more

    public var id: String { rawValue }

    public var titleKey: String {
        switch self {
        case .home: return "face_home"
        case .countries: return "face_countries"
        case .more: return "ios_tab_more"
        }
    }

    public var systemImage: String {
        switch self {
        case .home: return "house.fill"
        case .countries: return "globe"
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
    private let manager: ConnectionManager
    private let catalog: FreshCatalogClient
    private let stubCore: StubCore?
    private var timerTask: Task<Void, Never>?

    public init(
        store: EncryptedStore = .defaultStore(),
        core: (any Core)? = nil,
        vpnController: any VPNManagerControlling = StubVPNManagerController(),
        catalog: FreshCatalogClient = FreshCatalogClient()
    ) {
        self.store = store
        self.settings = store.loadSettings()
        self.ownServers = store.loadOwnServers()
        self.subscriptions = store.loadSubscriptions()
        let resolvedCore: any Core
        if let core {
            resolvedCore = core
            self.stubCore = core as? StubCore
        } else {
            let stub = StubCore()
            resolvedCore = stub
            self.stubCore = stub
        }
        self.manager = ConnectionManager(core: resolvedCore, vpnController: vpnController)
        self.catalog = catalog
        seedDefaultCatalogIfEmpty()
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
        Task {
            if connectionState.isConnected || connectionState.isBusy {
                await manager.disconnect()
                stopTimer()
                connectionState = .disconnected
                return
            }
            if !ownServers.isEmpty || settings.allowPublicServers {
                await connectNow()
            } else {
                // Ask explicit consent before downloading or connecting via stranger servers.
                showPublicConsentSheet = true
            }
        }
    }

    public func acceptPublicServersAndConnect() {
        showPublicConsentSheet = false
        settings.allowPublicServers = true
        persistSettings()
        Task {
            if publicServers.isEmpty {
                await refreshCatalog()
            }
            await connectNow()
        }
    }

    public func declinePublicServersConsent() {
        showPublicConsentSheet = false
    }

    public func connectNow(excludeCurrent: Bool = false) async {
        statusBanner = nil
        var updated = settings
        let event = await manager.connect(
            ownServers: ownServers,
            publicServers: publicServers,
            settings: &updated,
            excludeCurrent: excludeCurrent
        )
        settings = updated
        persistSettings()
        connectionState = event.state
        if event.state.isConnected {
            startTimer()
        } else {
            stopTimer()
        }
    }

    public func selectCountry(_ code: String?) {
        settings.selectedCountryCode = code
        settings.pinnedServerID = nil
        persistSettings()
        selectedTab = .home
        if connectionState.isConnected {
            Task { await connectNow() }
        }
    }

    public func switchServer() {
        Task {
            await connectNow(excludeCurrent: true)
        }
    }

    public func pause(minutes: Int = 15) {
        Task {
            let paused = await manager.pause(minutes: minutes, settings: settings)
            if paused {
                stopTimer()
                connectionState = await manager.currentState()
            } else {
                statusBanner = L10n.t("ios_kill_switch_pause_blocked")
            }
        }
    }

    public func importText(_ rawText: String, connectImmediately: Bool = false) -> Bool {
        let parsed = ShareLinkParser.parse(rawText, origin: .own)
        var changed = false

        if !parsed.servers.isEmpty {
            var existingIDs = Set(ownServers.map(\.id))
            for server in parsed.servers where existingIDs.insert(server.id).inserted {
                ownServers.insert(server, at: 0)
                changed = true
            }
            try? store.saveOwnServers(ownServers)
            statusBanner = L10n.t("review_works_of", "\(parsed.servers.count)", "\(parsed.servers.count)")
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

        if !changed {
            statusBanner = L10n.t("error_key")
            return false
        }

        if connectImmediately && !ownServers.isEmpty {
            selectedTab = .home
            showOwnServerSheet = false
            Task { await connectNow() }
        }
        return true
    }

    public func pinServer(_ server: ServerNode?) {
        settings.pinnedServerID = server?.id
        persistSettings()
    }

    public func deleteServer(_ server: ServerNode) {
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
        Task { await manager.applySettings(settings) }
    }

    public func setKillSwitch(_ enabled: Bool) {
        settings.killSwitchEnabled = enabled
        persistSettings()
        Task { await manager.applySettings(settings) }
    }

    public func setAllowPublicServers(_ enabled: Bool) {
        settings.allowPublicServers = enabled
        persistSettings()
        if enabled {
            Task { await refreshCatalog() }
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
            countries = summary.countries
            lastUpdated = summary.checkedAt ?? Date()
            let nodes = try await catalog.loadServerList(consent: settings.allowPublicServers)
            publicServers = nodes
            statusBanner = L10n.t("phone_lists_done")
        } catch {
            statusBanner = L10n.t("error_no_network")
        }
    }

    public func seedSnapshotState(_ stateName: String) {
        seedDefaultCatalogIfEmpty()
        switch stateName {
        case "connected":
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
            settings.selectedCountryCode = "US"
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
