// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

public struct CountriesView: View {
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
                LazyVStack(alignment: .leading, spacing: 11) {
                    Text(L10n.t("face_countries"))
                        .font(.largeTitle.weight(.bold))
                        .foregroundStyle(palette.text)
                        .accessibilityAddTraits(.isHeader)

                    searchField

                    if let updated = viewModel.lastUpdated {
                        Text(L10n.t(
                            "face_updated",
                            DateFormatter.localizedString(from: updated, dateStyle: .none, timeStyle: .short),
                            "\(viewModel.countries.count)"
                        ))
                        .font(.caption)
                        .foregroundStyle(palette.muted)
                    }

                    if viewModel.isRefreshingLists {
                        ProgressView(L10n.t("face_reading"))
                    } else if viewModel.countries.isEmpty {
                        Button(L10n.t("face_discover")) {
                            if viewModel.settings.allowPublicServers {
                                Task { await viewModel.refreshCatalog() }
                            } else {
                                viewModel.showPublicConsentSheet = true
                            }
                        }
                        .buttonStyle(.bordered)
                        .tint(palette.accent)
                    }
                    sortChips
                    fastestRow

                    if !viewModel.ownServers.isEmpty {
                        ownServersSection
                    }

                    ForEach(viewModel.filteredCountries) { country in
                        countryRow(country)
                    }

                    if viewModel.filteredCountries.isEmpty {
                        Text(L10n.t(viewModel.countries.isEmpty ? "face_empty" : "face_nothing"))
                            .font(.subheadline)
                            .foregroundStyle(palette.muted)
                            .padding(.vertical, 24)
                            .frame(maxWidth: .infinity)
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

    private var searchField: some View {
        HStack(spacing: 10) {
            Image(systemName: "magnifyingglass")
                .foregroundStyle(palette.muted)
            TextField(L10n.t("face_find"), text: $viewModel.searchQuery)
                .foregroundStyle(palette.text)
                .autocorrectionDisabled()
            if !viewModel.searchQuery.isEmpty {
                Button {
                    viewModel.searchQuery = ""
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundStyle(palette.muted)
                }
                .accessibilityLabel(L10n.t("field_clear"))
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 12)
        .background(RoundedRectangle(cornerRadius: 24, style: .continuous).fill(palette.surfaceTranslucent))
        .overlay(RoundedRectangle(cornerRadius: 24, style: .continuous).stroke(palette.border, lineWidth: 1))
    }

    private var sortChips: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(CountrySortOrder.allCases) { order in
                    let selected = viewModel.sortOrder == order
                    Button {
                        viewModel.sortOrder = order
                    } label: {
                        Text(L10n.t(order.localizationKey))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(selected ? palette.accent : palette.text)
                            .padding(.horizontal, 14)
                            .padding(.vertical, 8)
                            .background(
                                Capsule().fill(selected ? palette.accent.opacity(0.16) : palette.surfaceTranslucent)
                            )
                            .overlay(
                                Capsule().stroke(selected ? palette.accent : palette.border, lineWidth: 1)
                            )
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }

    private var fastestRow: some View {
        let isSelected = viewModel.settings.selectedCountryCode == nil
        return Button {
            viewModel.selectCountry(nil)
        } label: {
            HStack(spacing: 12) {
                Image(systemName: "bolt.fill")
                    .font(.title3.weight(.bold))
                    .foregroundStyle(.white)
                    .frame(width: 34)
                Text(L10n.t("face_fastest"))
                    .font(.headline.weight(.bold))
                    .foregroundStyle(.white)
                Spacer()
                if isSelected {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.title3)
                        .foregroundStyle(.white)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 14)
            .background(
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .fill(
                        LinearGradient(
                            colors: [palette.accentDeep, Color(hex: 0x087350)],
                            startPoint: .leading,
                            endPoint: .trailing
                        )
                    )
            )
            .overlay(
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .stroke(palette.accent.opacity(0.65), lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
    }

    private var ownServersSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(L10n.t("own_yours"))
                .font(.caption.weight(.semibold))
                .foregroundStyle(palette.muted)
                .padding(.top, 4)
            ForEach(viewModel.ownServers) { server in
                HStack(spacing: 12) {
                    FlagBadgeView(countryCode: server.countryCode, size: 36, palette: palette)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(server.title)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.text)
                            .lineLimit(1)
                        Text(L10n.t("kind_own"))
                            .font(.caption)
                            .foregroundStyle(palette.accent)
                    }
                    Spacer()
                    if viewModel.settings.pinnedServerID == server.id {
                        Image(systemName: "pin.fill")
                            .foregroundStyle(palette.accent)
                    }
                }
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 16).fill(palette.surfaceTranslucent))
                .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.border, lineWidth: 1))
                .accessibilityElement(children: .combine)
                .accessibilityAddTraits(.isButton)
                .onTapGesture {
                    viewModel.pinServer(viewModel.settings.pinnedServerID == server.id ? nil : server)
                }
            }
        }
    }

    private func counts(_ country: CountrySummary) -> String {
        if country.workingCount == 0 { return L10n.t("face_try", "\(country.listedCount)") }
        return L10n.t("face_counts", "\(country.workingCount)", "\(country.listedCount)")
    }

    private func countryRow(_ country: CountrySummary) -> some View {
        let isConnectedHere: Bool = {
            if case .connected(let session) = viewModel.connectionState {
                return (session.verifiedExitCountry ?? session.server.countryCode) == country.code
            }
            return false
        }()
        return Button {
            viewModel.selectCountry(country.code)
        } label: {
            HStack(spacing: 14) {
                FlagBadgeView(countryCode: country.code, size: 42, palette: palette)
                VStack(alignment: .leading, spacing: 3) {
                    Text(L10n.countryName(for: country.code))
                        .font(.headline.weight(.bold))
                        .foregroundStyle(palette.text)
                    Text(
                        isConnectedHere
                            ? L10n.t("health_connected")
                            : counts(country)
                    )
                    .font(.caption)
                    .foregroundStyle(isConnectedHere ? palette.accent : palette.muted)
                }
                Spacer()
                SignalBarsView(tier: country.speedTier, palette: palette)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 12)
            .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(palette.surfaceTranslucent))
            .overlay(
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .stroke(isConnectedHere ? palette.accent.opacity(0.65) : palette.border, lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
        .accessibilityLabel("\(L10n.countryName(for: country.code)), \(isConnectedHere ? L10n.t("health_connected") : counts(country))")
    }
}
