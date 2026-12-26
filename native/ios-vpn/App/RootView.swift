// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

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
        .sheet(isPresented: $viewModel.showOwnServerSheet) {
            OwnServerView(viewModel: viewModel, palette: palette)
        }
        .sheet(isPresented: $viewModel.showSafetySheet) {
            SafetySheetView(palette: palette)
        }
        .sheet(isPresented: $viewModel.showHowItWorksSheet) {
            InfoSheetView(
                titleKey: "face_how_title",
                entries: [
                    ("face_how_from", "face_how_from_text"),
                    ("face_how_grow", "face_how_grow_text"),
                    ("face_how_check", "face_how_check_text"),
                    ("face_how_numbers", "face_how_numbers_text"),
                    ("face_how_empty", "face_how_empty_text"),
                ],
                palette: palette
            )
        }
        .sheet(isPresented: $viewModel.showLicensesSheet) {
            InfoSheetView(
                titleKey: "licences_title",
                entries: [
                    ("licences_title", "ios_licences_summary"),
                    ("licences_source", "ios_signed_verified"),
                ],
                palette: palette
            )
        }
        .onOpenURL { url in
            _ = viewModel.importText(url.absoluteString, connectImmediately: false)
            viewModel.showOwnServerSheet = true
        }
    }

    private var iPhoneLayout: some View {
        ZStack(alignment: .bottom) {
            tabContent(viewModel.selectedTab)
                .frame(maxWidth: .infinity, maxHeight: .infinity)

            floatingTabBar
                .padding(.horizontal, 14)
                .padding(.bottom, 8)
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
                    .padding(.vertical, 10)
                    .background(
                        RoundedRectangle(cornerRadius: 22, style: .continuous)
                            .fill(selected ? palette.accent.opacity(palette.isDark ? 0.16 : 0.10) : .clear)
                    )
                }
                .buttonStyle(.plain)
                .accessibilityLabel(L10n.t(tab.titleKey))
                .accessibilityAddTraits(selected ? [.isButton, .isSelected] : [.isButton])
            }
        }
        .padding(6)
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
