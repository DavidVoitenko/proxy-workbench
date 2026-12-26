// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

public struct HomeView: View {
    @ObservedObject public var viewModel: AppViewModel
    public let palette: PWPalette
    @ViewState private var confirmPause = false

    public init(viewModel: AppViewModel, palette: PWPalette) {
        self.viewModel = viewModel
        self.palette = palette
    }

    public var body: some View {
        ZStack {
            AuroraBackdropView(palette: palette, isConnected: viewModel.connectionState.isConnected)

            ScrollView(showsIndicators: false) {
                VStack(spacing: viewModel.connectionState.isConnected ? 10 : 24) {
                    headerRow
                    statusHeader
                    powerButton
                    countryCard
                    #if BROWSER
                    BrowserScope(model: viewModel, palette: palette)
                    #endif
                    if shouldShowStrangerWarning {
                        strangerWarningCard
                    }
                    if case .connected(let session) = viewModel.connectionState {
                        exitBadge(countryCode: session.verifiedExitCountry)
                        #if !BROWSER
                        trafficCard(session.traffic)
                        #endif
                        bottomActionRow
                    } else if case .failed(let reason) = viewModel.connectionState {
                        errorCard(reason)
                    }
                    Spacer(minLength: 8)
                }
                .padding(.horizontal, 18)
                .padding(.top, 8)
                .frame(maxWidth: 560)
                .frame(maxWidth: .infinity)
            }
        }
    }

    private var appTitleKey: String {
        #if BROWSER
        return "browser_app"
        #else
        return "ios_app_title"
        #endif
    }

    private var headerRow: some View {
        HStack(spacing: 10) {
            ZStack {
                Circle()
                    .fill(
                        RadialGradient(
                            colors: [palette.accentBright, palette.accentDeep],
                            center: .center,
                            startRadius: 2,
                            endRadius: 18
                        )
                    )
                    .frame(width: 34, height: 34)
                Image(systemName: "power")
                    .font(.system(size: 16, weight: .bold))
                    .foregroundStyle(.white)
            }
            Text(L10n.t(appTitleKey))
                .font(.title2.weight(.bold))
                .foregroundStyle(palette.text)
        }
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isHeader)
    }

    private var statusHeader: some View {
        VStack(spacing: 4) {
            Text(statusTitle)
                .font(.title.weight(.bold))
                .foregroundStyle(palette.text)
                .multilineTextAlignment(.center)
            if viewModel.connectionState.isConnected {
                Text(L10n.formatDuration(seconds: viewModel.elapsedSeconds))
                    .font(.system(size: 32, weight: .bold, design: .rounded).monospacedDigit())
                    .foregroundStyle(palette.text.opacity(0.92))
            } else if case .paused(let until) = viewModel.connectionState {
                Text(L10n.t("quick_paused_until", DateFormatter.localizedString(from: until, dateStyle: .none, timeStyle: .short)))
                    .font(.subheadline)
                    .foregroundStyle(palette.warn)
            } else if case .disconnected = viewModel.connectionState {
                Text(L10n.t(viewModel.ownServers.isEmpty ? "home_no_keys" : "key_chosen"))
                    .font(.subheadline)
                    .foregroundStyle(palette.muted)
                    .multilineTextAlignment(.center)
            }
        }
        .padding(.top, 2)
        .padding(.horizontal, 12)
        .padding(.vertical, 5)
        .background(RoundedRectangle(cornerRadius: 18).fill(palette.background.opacity(viewModel.connectionState.isConnected ? 0.18 : 0.78)))
        .accessibilityElement(children: .combine)
        .accessibilityLabel(statusTitle)
        .accessibilityValue(viewModel.connectionState.isConnected ? L10n.formatDuration(seconds: viewModel.elapsedSeconds) : "")
        .accessibilityIdentifier("vpn_status")
        .accessibilityAddTraits(.isHeader)
    }

    private var powerButton: some View {
        Button {
            viewModel.toggleConnection()
        } label: {
            ZStack {
                if viewModel.connectionState.isConnected {
                    Circle()
                        .fill(palette.accent.opacity(palette.isDark ? 0.25 : 0.16))
                        .frame(width: 162, height: 162)
                        .blur(radius: 14)
                }
                Circle()
                    .fill(buttonGradient)
                    .frame(width: 162, height: 162)
                    .overlay(
                        Circle()
                            .stroke(
                                viewModel.connectionState.isConnected ? palette.accent.opacity(0.85) : palette.border,
                                lineWidth: 2
                            )
                    )
                    .shadow(
                        color: viewModel.connectionState.isConnected ? palette.accent.opacity(0.38) : .clear,
                        radius: 22
                    )
                if viewModel.connectionState.isBusy {
                    Circle()
                        .trim(from: 0, to: 0.72)
                        .stroke(palette.accent, style: StrokeStyle(lineWidth: 4, lineCap: .round))
                        .frame(width: 174, height: 174)
                }
                VStack(spacing: 8) {
                    Image(systemName: "power")
                        .font(.system(size: 40, weight: .semibold))
                        .foregroundStyle(viewModel.connectionState.isConnected ? .white : palette.text)
                    Text(buttonLabel)
                        .font(.headline.weight(.bold))
                        .lineLimit(2)
                        .minimumScaleFactor(0.7)
                        .frame(maxWidth: 140)
                        .foregroundStyle(viewModel.connectionState.isConnected ? .white : palette.text)
                }
            }
        }
        .buttonStyle(.plain)
        .padding(.vertical, 6)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(buttonLabel)
        .accessibilityValue(statusTitle)
        #if BROWSER
        .accessibilityHint(L10n.t("browser_scope"))
        #else
        .accessibilityHint(L10n.t("ios_a11y_toggle_vpn"))
        #endif
        .accessibilityAddTraits(.isButton)
        .accessibilityIdentifier("vpn_power_button")
    }

    private var countryCard: some View {
        Button {
            viewModel.selectedTab = .countries
        } label: {
            HStack(spacing: 14) {
                FlagBadgeView(countryCode: displayedCountryCode, size: 46, palette: palette)
                VStack(alignment: .leading, spacing: 3) {
                    Text(displayedCountryName)
                        .font(.headline.weight(.bold))
                        .foregroundStyle(palette.text)
                    Text(displayedKindLabel)
                        .font(.subheadline.weight(.medium))
                        .foregroundStyle(isUsingStranger ? palette.warn : palette.accent)
                }
                Spacer()
                Image(systemName: "chevron.forward")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(palette.muted)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(
                RoundedRectangle(cornerRadius: 20, style: .continuous)
                    .fill(palette.surfaceTranslucent)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 20, style: .continuous)
                    .stroke(palette.border, lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("vpn_country")
        .accessibilityLabel("\(L10n.t("ios_a11y_country_picker")): \(displayedCountryName)")
    }

    private var strangerWarningCard: some View {
        HStack(alignment: .top, spacing: 14) {
            Image(systemName: "lock")
                .font(.title3.weight(.semibold))
                .foregroundStyle(palette.warn)
                .padding(.top, 2)
            VStack(alignment: .leading, spacing: 6) {
                Text(L10n.t("ios_warning_stranger_title"))
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(palette.text)
                    .fixedSize(horizontal: false, vertical: true)
                Button {
                    viewModel.showSafetySheet = true
                } label: {
                    Text(L10n.t("risk_title"))
                        .font(.subheadline.weight(.semibold))
                        .underline()
                        .foregroundStyle(palette.warn)
                }
                .buttonStyle(.plain)
            }
            Spacer()
        }
        .padding(12)
        .background(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .fill(palette.warnSurface)
        )
        .overlay(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .stroke(palette.warnBorder, lineWidth: 1)
        )
    }

    private func exitBadge(countryCode: String?) -> some View {
        HStack(spacing: 8) {
            Image(systemName: "checkmark.shield")
                .foregroundStyle(palette.accent)
            Text(
                countryCode.map { L10n.t("face_exit", L10n.countryName(for: $0)) }
                ?? L10n.t("face_unknown")
            )
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(palette.text)
        }
        .accessibilityElement(children: .combine)
    }

    private func trafficCard(_ traffic: TrafficSnapshot) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Label(L10n.formatMbps(traffic.downloadMbps), systemImage: "arrow.down")
                    .font(.headline.weight(.bold).monospacedDigit())
                    .foregroundStyle(palette.text)
                Spacer()
                Label(L10n.formatMbps(traffic.uploadMbps), systemImage: "arrow.up")
                    .font(.headline.weight(.bold).monospacedDigit())
                    .foregroundStyle(palette.text)
            }
            Text("\(L10n.t("ui_today")) · \(L10n.formatBytes(traffic.totalBytes))")
                .font(.caption)
                .foregroundStyle(palette.muted)
            SparklineView(samples: traffic.samples, color: palette.accent)
                .frame(height: 20)
                .accessibilityHidden(true)
        }
        .padding(12)
        .background(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .fill(palette.surfaceTranslucent)
        )
        .overlay(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .stroke(palette.border, lineWidth: 1)
        )
    }

    private var bottomActionRow: some View {
        HStack(spacing: 12) {
            Button {
                viewModel.switchServer()
            } label: {
                Label(L10n.t("face_other"), systemImage: "arrow.left.arrow.right")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(palette.text)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 12)
                    .background(Capsule().fill(palette.surfaceTranslucent))
                    .overlay(Capsule().stroke(palette.border, lineWidth: 1))
            }
            .buttonStyle(.plain)
            .accessibilityIdentifier("vpn_switch_server")

            Button {
                confirmPause = true
            } label: {
                Label(L10n.t("quick_pause"), systemImage: "clock")
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(palette.text)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 12)
                    .background(Capsule().fill(palette.surfaceTranslucent))
                    .overlay(Capsule().stroke(palette.border, lineWidth: 1))
            }
            .buttonStyle(.plain)
            .disabled(viewModel.settings.killSwitchEnabled || viewModel.settings.alwaysOnDemand)
            .confirmationDialog(pauseMessage, isPresented: $confirmPause, titleVisibility: .visible) {
                Button(L10n.t("quick_pause_15")) { viewModel.pause(minutes: 15) }
                Button(L10n.t("cancel"), role: .cancel) {}
            }
        }
    }

    private var pauseMessage: String {
        #if BROWSER
        return L10n.t("quick_pause") + " · " + L10n.t("browser_wait")
        #else
        return L10n.t("quick_pause_hide_ask")
        #endif
    }

    private func errorCard(_ reason: String) -> some View {
        HStack(spacing: 12) {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(palette.bad)
            Text(reason == "kill_switch_blocked" || reason == "kill_switch_no_server"
                 ? L10n.t("routes_hide_hint")
                 : L10n.t(reason == "offline" ? "trouble_no_network" : (reason == "profile_failed" ? "error_generic" : "health_no_key")))
                .font(.subheadline)
                .foregroundStyle(palette.text)
            Spacer()
        }
        .padding(14)
        .background(RoundedRectangle(cornerRadius: 16).fill(palette.badSurface))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.badBorder, lineWidth: 1))
    }

    private var buttonGradient: RadialGradient {
        if viewModel.connectionState.isConnected {
            return RadialGradient(
                colors: [Color(hex: 0x045739), Color(hex: 0x00875A), palette.accent],
                center: .center,
                startRadius: 18,
                endRadius: 83
            )
        }
        return RadialGradient(
            colors: palette.isDark
                ? [Color(hex: 0x16242A), Color(hex: 0x0C1518)]
                : [Color.white, Color(hex: 0xE7EFEF)],
            center: .center,
            startRadius: 10,
            endRadius: 92
        )
    }

    private var statusTitle: String {
        switch viewModel.connectionState {
        #if BROWSER
        case .disconnected: return L10n.t("browser_off")
        #else
        case .disconnected: return L10n.t("face_off")
        #endif
        case .findingServer(let checked, let total):
            if total == 0 { return L10n.t("games_connecting") }
            return "\(L10n.t("face_home_connecting")) (\(checked)/\(total))"
        case .verifyingExit: return L10n.t("ios_verifying_exit")
        case .connected: return L10n.t("health_connected")
        case .reconnecting(let reason): return L10n.t(reason == "verifying" ? "ios_verifying_exit" : "face_home_weak")
        case .paused: return L10n.t("quick_pause")
        case .failed(let reason): return L10n.t(reason == "offline" ? "site_offline" : "face_home_stopped")
        }
    }

    private var buttonLabel: String {
        switch viewModel.connectionState {
        case .connected, .findingServer, .verifyingExit, .reconnecting:
            return L10n.t("disconnect")
        case .failed:
            #if BROWSER
            return L10n.t("disconnect")
            #else
            return L10n.t("connect")
            #endif
        case .disconnected, .paused:
            return L10n.t("connect")
        }
    }

    private var displayedCountryCode: String? {
        if case .connected(let session) = viewModel.connectionState {
            return session.verifiedExitCountry ?? session.server.countryCode
        }
        return viewModel.settings.selectedCountryCode
    }

    private var displayedCountryName: String {
        if let code = displayedCountryCode {
            return L10n.countryName(for: code)
        }
        return L10n.t("face_fastest")
    }

    private var isUsingStranger: Bool {
        if case .connected(let session) = viewModel.connectionState {
            return session.server.origin.isStranger
        }
        return viewModel.ownServers.isEmpty
    }

    private var displayedKindLabel: String {
        isUsingStranger ? L10n.t("kind_free") : L10n.t("kind_own")
    }

    private var shouldShowStrangerWarning: Bool {
        if case .connected(let session) = viewModel.connectionState {
            return session.server.origin.isStranger
        }
        return false
    }
}

private struct SparklineView: View {
    let samples: [Double]
    let color: Color

    var body: some View {
        Canvas { context, size in
            let pts = samples.isEmpty ? [0.08, 0.08, 0.08, 0.08] : samples
            guard pts.count >= 2 else { return }
            let maxVal = max(pts.max() ?? 1.0, 0.1)
            let step = size.width / CGFloat(pts.count - 1)
            var path = Path()
            for (index, val) in pts.enumerated() {
                let x = CGFloat(index) * step
                let y = size.height - CGFloat(val / maxVal) * (size.height - 4) - 2
                if index == 0 {
                    path.move(to: CGPoint(x: x, y: y))
                } else {
                    path.addLine(to: CGPoint(x: x, y: y))
                }
            }
            context.stroke(path, with: .color(color), style: StrokeStyle(lineWidth: 2.2, lineCap: .round, lineJoin: .round))
        }
    }
}
