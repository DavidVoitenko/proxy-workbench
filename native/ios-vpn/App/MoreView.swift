// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

public struct MoreView: View {
    @ObservedObject public var viewModel: AppViewModel
    public let palette: PWPalette

    public init(viewModel: AppViewModel, palette: PWPalette) {
        self.viewModel = viewModel
        self.palette = palette
    }

    public var body: some View {
        ZStack {
            SubtleArcBackdropView(palette: palette)

            ScrollView(showsIndicators: false) {
                VStack(alignment: .leading, spacing: 14) {
                    Text(L10n.t("ios_tab_more"))
                        .font(.largeTitle.weight(.bold))
                        .foregroundStyle(palette.text)
                        .accessibilityAddTraits(.isHeader)

                    actionCard(
                        icon: "key.fill",
                        title: L10n.t("ios_own_screen_title"),
                        subtitle: viewModel.ownServers.isEmpty
                            ? L10n.t("own_lead")
                            : "\(L10n.t("own_yours")): \(viewModel.ownServers.count)"
                    ) {
                        viewModel.showOwnServerSheet = true
                    }

                    protectionCard.disabled(viewModel.applyingProtection)
                    appearanceCard

                    if viewModel.settings.allowPublicServers {
                        actionCard(
                        icon: "arrow.clockwise",
                        title: L10n.t("phone_lists"),
                        subtitle: L10n.t(viewModel.lastUpdated == nil ? "face_unchecked" : "phone_lists_done")
                    ) {
                            Task { await viewModel.refreshCatalog() }
                        }
                    }

                    actionCard(
                        icon: "shield.lefthalf.filled",
                        title: L10n.t("risk_title"),
                        subtitle: L10n.t("risk_lead")
                    ) {
                        viewModel.showSafetySheet = true
                    }

                    actionCard(
                        icon: "info.circle",
                        title: L10n.t("face_how_title"),
                        subtitle: L10n.t("face_how_from")
                    ) {
                        viewModel.showHowItWorksSheet = true
                    }

                    actionCard(
                        icon: "doc.text",
                        title: L10n.t("licences_title"),
                        subtitle: "GPL-3.0-only + App Store exception"
                    ) {
                        viewModel.showLicensesSheet = true
                    }

                    if let banner = viewModel.statusBanner {
                        Text(banner)
                            .font(.caption)
                            .foregroundStyle(palette.accent)
                            .padding(.top, 4)
                    }

                    Spacer(minLength: 8)
                }
                .padding(.horizontal, 18)
                .padding(.top, 14)
                .frame(maxWidth: 560)
                .frame(maxWidth: .infinity)
            }
        }
    }

    private var protectionCard: some View {
        VStack(alignment: .leading, spacing: 14) {
            #if BROWSER
            Text(L10n.t("browser_catalog"))
                .font(.caption).foregroundStyle(palette.muted)
            #else
            toggleRow(
                title: L10n.t("ios_on_demand_title"),
                hint: L10n.t("ios_on_demand_hint"),
                isOn: Binding(
                    get: { viewModel.settings.alwaysOnDemand },
                    set: { viewModel.setAlwaysOnDemand($0) }
                )
            )
            Divider().background(palette.border)
            toggleRow(
                title: L10n.t("ios_kill_switch_title"),
                hint: L10n.t("ios_kill_switch_hint"),
                isOn: Binding(
                    get: { viewModel.settings.killSwitchEnabled },
                    set: { viewModel.setKillSwitch($0) }
                )
            )
            Divider().background(palette.border)
            #endif
            toggleRow(
                title: L10n.t("ios_public_servers_title"),
                hint: L10n.t("ios_public_servers_hint"),
                isOn: Binding(
                    get: { viewModel.settings.allowPublicServers },
                    set: { viewModel.setAllowPublicServers($0) }
                )
            )
        }
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 18).fill(palette.surfaceTranslucent))
        .overlay(RoundedRectangle(cornerRadius: 18).stroke(palette.border, lineWidth: 1))
    }

    private var appearanceCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(L10n.t("ios_theme_title"))
                .font(.headline.weight(.bold))
                .foregroundStyle(palette.text)
            HStack(spacing: 8) {
                ForEach(ThemeChoice.allCases) { theme in
                    let selected = viewModel.settings.theme == theme
                    Button {
                        viewModel.setTheme(theme)
                    } label: {
                        Text(themeTitle(theme))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(selected ? palette.accent : palette.text)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 10)
                            .background(RoundedRectangle(cornerRadius: 12).fill(selected ? palette.accent.opacity(0.16) : .clear))
                            .overlay(RoundedRectangle(cornerRadius: 12).stroke(selected ? palette.accent : palette.border, lineWidth: 1))
                    }
                    .buttonStyle(.plain)
                }
            }
        }
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 18).fill(palette.surfaceTranslucent))
        .overlay(RoundedRectangle(cornerRadius: 18).stroke(palette.border, lineWidth: 1))
    }

    private func toggleRow(title: String, hint: String, isOn: Binding<Bool>) -> some View {
        Toggle(isOn: isOn) {
            VStack(alignment: .leading, spacing: 3) {
                Text(title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(palette.text)
                Text(hint)
                    .font(.caption)
                    .foregroundStyle(palette.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .tint(palette.accent)
    }

    private func actionCard(icon: String, title: String, subtitle: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 14) {
                Image(systemName: icon)
                    .font(.title3)
                    .foregroundStyle(palette.accent)
                    .frame(width: 32)
                VStack(alignment: .leading, spacing: 2) {
                    Text(title)
                        .font(.headline.weight(.semibold))
                        .foregroundStyle(palette.text)
                    Text(subtitle)
                        .font(.caption)
                        .foregroundStyle(palette.muted)
                        .lineLimit(2)
                }
                Spacer()
                Image(systemName: "chevron.forward")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(palette.muted)
            }
            .padding(16)
            .background(RoundedRectangle(cornerRadius: 18).fill(palette.surfaceTranslucent))
            .overlay(RoundedRectangle(cornerRadius: 18).stroke(palette.border, lineWidth: 1))
        }
        .buttonStyle(.plain)
    }

    private func themeTitle(_ choice: ThemeChoice) -> String {
        switch choice {
        case .dark: return L10n.t("ios_theme_dark")
        case .light: return L10n.t("ios_theme_light")
        case .system: return L10n.t("ios_theme_system")
        }
    }
}

public struct SafetySheetView: View {
    public let palette: PWPalette
    @Environment(\.dismiss) private var dismiss

    public init(palette: PWPalette) {
        self.palette = palette
    }

    public var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Text(L10n.t("risk_lead"))
                        .font(.body)
                        .foregroundStyle(palette.text)
                    section("risk_free", "risk_free_sees")
                    section("risk_own", "risk_own_sees")
                    section("risk_forged", "risk_forged_text")
                    #if BROWSER
                    section("risk_lock", "risk_lock_text")
                    #else
                    section("risk_plain", "risk_plain_text")
                    #endif
                    section("risk_limits", "risk_limits_owner")
                    section("risk_rules", "risk_rules_law")
                }
                .padding(18)
            }
            .background(palette.background.ignoresSafeArea())
            .navigationTitle(L10n.t("risk_title"))
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.t("close")) { dismiss() }
                }
            }
        }
    }

    private func section(_ titleKey: String, _ bodyKey: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(L10n.t(titleKey))
                .font(.headline.weight(.bold))
                .foregroundStyle(palette.text)
            Text(L10n.t(bodyKey))
                .font(.subheadline)
                .foregroundStyle(palette.muted)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 16).fill(palette.surface))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.border, lineWidth: 1))
    }
}

public struct InfoSheetView: View {
    public let titleKey: String
    public let entries: [(String, String)]
    public let palette: PWPalette
    @Environment(\.dismiss) private var dismiss

    public init(titleKey: String, entries: [(String, String)], palette: PWPalette) {
        self.titleKey = titleKey
        self.entries = entries
        self.palette = palette
    }

    public var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    ForEach(Array(entries.enumerated()), id: \.offset) { _, pair in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(L10n.t(pair.0))
                                .font(.headline.weight(.bold))
                                .foregroundStyle(palette.text)
                            Text(L10n.t(pair.1))
                                .font(.subheadline)
                                .foregroundStyle(palette.muted)
                        }
                        .padding(14)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: 16).fill(palette.surface))
                        .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.border, lineWidth: 1))
                    }
                }
                .padding(18)
            }
            .background(palette.background.ignoresSafeArea())
            .navigationTitle(L10n.t(titleKey))
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.t("close")) { dismiss() }
                }
            }
        }
    }
}
