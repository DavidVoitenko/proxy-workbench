// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

// Use the property wrapper shared by Xcode 16 and 27 without a macro plug-in.
typealias ViewState<Value> = SwiftUI.State<Value>

public struct RootView: View {
    @ObservedObject public var viewModel: AppViewModel
    @Environment(\.colorScheme) private var systemScheme
    @Environment(\.horizontalSizeClass) private var sizeClass

    public init(viewModel: AppViewModel) {
        self.viewModel = viewModel
    }

    private var palette: PWPalette {
        let dark: Bool
        switch viewModel.settings.theme {
        case .dark: dark = true
        case .light: dark = false
        case .system: dark = (systemScheme == .dark)
        }
        return PWPalette(isDark: dark)
    }

    public var body: some View {
        Group {
            if sizeClass == .regular {
                iPadLayout
            } else {
                iPhoneLayout
            }
        }
        .preferredColorScheme(viewModel.preferredColorScheme)
        #if DEBUG && targetEnvironment(simulator)
        .onAppear {
            let args = ProcessInfo.processInfo.arguments
            guard let i = args.firstIndex(of: "--capture"), args.indices.contains(i + 1),
                  let id = UUID(uuidString: args[i + 1]) else { return }
            let path = URL.documentsDirectory.appendingPathComponent("screen-ready")
            try? Data(id.uuidString.utf8).write(to: path, options: .atomic)
        }
        #endif
        .sheet(isPresented: $viewModel.showOwnServerSheet) {
            OwnServerView(viewModel: viewModel, palette: palette)
        }
        .sheet(isPresented: $viewModel.showPublicConsentSheet) {
            PublicConsentSheetView(viewModel: viewModel, palette: palette)
        }
        .sheet(isPresented: $viewModel.showSafetySheet) {
            SafetySheetView(palette: palette)
        }
        .sheet(isPresented: $viewModel.showHowItWorksSheet) {
            InfoSheetView(
                titleKey: "face_how_title",
                entries: [
                    ("face_how_from", "face_how_from_text"),
                    ("face_how_check", "face_how_check_text"),
                    ("face_how_empty", "face_how_empty_text"),
                ],
                palette: palette
            )
        }
        .sheet(isPresented: $viewModel.showLicensesSheet) {
            InfoSheetView(
                titleKey: "licences_title",
                entries: [("licences_title", licenseKey)],
                palette: palette
            )
        }
        .onOpenURL { url in
            #if BROWSER
            guard url.absoluteString.utf8.count <= ShareLinkParser.maxLinkBytes else { return }
            viewModel.pendingImport = url.absoluteString
            #else
            _ = viewModel.importText(url.absoluteString, connectImmediately: false)
            #endif
            viewModel.showOwnServerSheet = true
        }
    }

    private var licenseKey: String {
        #if BROWSER
        return "browser_license"
        #else
        return "ios_licences_summary"
        #endif
    }

    private var iPhoneLayout: some View {
        tabContent(viewModel.selectedTab)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .safeAreaInset(edge: .bottom, spacing: 0) {
                floatingTabBar
                    .padding(.horizontal, 12)
                    .padding(.bottom, 4)
                    .background(palette.background)
            }
    }

    private var iPadLayout: some View {
        NavigationSplitView {
            List(AppTab.allCases, selection: Binding(
                get: { viewModel.selectedTab },
                set: { if let next = $0 { viewModel.selectedTab = next } }
            )) { tab in
                Label(L10n.t(tab.titleKey), systemImage: tab.systemImage)
                    .tag(tab)
            }
            .navigationTitle(L10n.t("ios_app_title"))
        } detail: {
            tabContent(viewModel.selectedTab)
        }
        .tint(palette.accent)
    }

    @ViewBuilder
    private func tabContent(_ tab: AppTab) -> some View {
        switch tab {
        case .home:
            HomeView(viewModel: viewModel, palette: palette)
        case .countries:
            CountriesView(viewModel: viewModel, palette: palette)
        #if BROWSER
        case .browser:
            BrowserView(model: viewModel, session: viewModel.browser, palette: palette)
        #endif
        case .more:
            MoreView(viewModel: viewModel, palette: palette)
        }
    }

    private var floatingTabBar: some View {
        HStack(spacing: 4) {
            ForEach(AppTab.allCases) { tab in
                let selected = viewModel.selectedTab == tab
                Button {
                    viewModel.selectedTab = tab
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: tab.systemImage)
                            .font(.system(size: 19, weight: .semibold))
                        Text(L10n.t(tab.titleKey))
                            .font(.caption.weight(.semibold))
                    }
                    .foregroundStyle(selected ? palette.accent : palette.muted)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 7)
                    .background(
                        RoundedRectangle(cornerRadius: 22, style: .continuous)
                            .fill(selected ? palette.accent.opacity(palette.isDark ? 0.16 : 0.10) : .clear)
                    )
                }
                .buttonStyle(.plain)
                .accessibilityLabel(L10n.t(tab.titleKey))
                .accessibilityIdentifier("tab_" + tab.rawValue)
                .accessibilityAddTraits(selected ? [.isButton, .isSelected] : [.isButton])
            }
        }
        .padding(5)
        .background(
            Capsule(style: .continuous)
                .fill(palette.navBar)
        )
        .overlay(
            Capsule(style: .continuous)
                .stroke(palette.border, lineWidth: 1)
        )
        .shadow(color: .black.opacity(palette.isDark ? 0.45 : 0.12), radius: 16, y: 6)
    }
}

public struct PublicConsentSheetView: View {
    @ObservedObject public var viewModel: AppViewModel
    public let palette: PWPalette

    public init(viewModel: AppViewModel, palette: PWPalette) {
        self.viewModel = viewModel
        self.palette = palette
    }

    public var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    Text(L10n.t("ios_warning_stranger_title"))
                        .font(.title3.weight(.bold))
                        .foregroundStyle(palette.warn)

                    VStack(alignment: .leading, spacing: 6) {
                        Text(L10n.t("risk_free"))
                            .font(.headline.weight(.bold))
                            .foregroundStyle(palette.text)
                        Text(L10n.t("risk_free_sees"))
                            .font(.subheadline)
                            .foregroundStyle(palette.muted)
                        Text(L10n.t("risk_free_never"))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.warn)
                    }
                    .padding(14)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: 16).fill(palette.warnSurface))
                    .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.warnBorder, lineWidth: 1))

                    #if BROWSER
                    Text(L10n.t("browser_catalog"))
                        .foregroundStyle(palette.muted)
                    #endif
                    Button {
                        viewModel.acceptPublicServersAndConnect()
                    } label: {
                        Text(L10n.t("face_way_fast"))
                            .font(.headline.weight(.bold))
                            .foregroundStyle(palette.isDark ? Color(hex: 0x062018) : .white)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 14)
                            .background(Capsule().fill(palette.accent))
                    }
                    .buttonStyle(.plain)

                    Button {
                        viewModel.declinePublicServersConsent()
                        viewModel.showOwnServerSheet = true
                    } label: {
                        Text(L10n.t("ios_own_screen_title"))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.text)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 12)
                            .background(Capsule().fill(palette.surface))
                            .overlay(Capsule().stroke(palette.border, lineWidth: 1))
                    }
                    .buttonStyle(.plain)
                }
                .padding(18)
            }
            .background(palette.background.ignoresSafeArea())
            .navigationTitle(L10n.t("face_way_title"))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(L10n.t("cancel")) {
                        viewModel.declinePublicServersConsent()
                    }
                }
            }
        }
    }
}
