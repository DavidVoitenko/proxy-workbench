// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI
#if canImport(UniformTypeIdentifiers)
import UniformTypeIdentifiers
#endif
#if canImport(UIKit)
import UIKit
#endif

public struct OwnServerView: View {
    @ObservedObject public var viewModel: AppViewModel
    public let palette: PWPalette
    @Environment(\.dismiss) private var dismiss

    @ViewState private var inputText = ""
    @ViewState private var showQRScanner = false
    @ViewState private var showFileImporter = false
    #if BROWSER
    @ViewState private var pendingSubscription: SubscriptionEntry?
    #endif

    public init(viewModel: AppViewModel, palette: PWPalette) {
        self.viewModel = viewModel
        self.palette = palette
    }

    public var body: some View {
        ZStack {
            SubtleArcBackdropView(palette: palette)

            ScrollView(showsIndicators: false) {
                VStack(alignment: .leading, spacing: 18) {
                    HStack(spacing: 12) {
                        Button {
                            dismiss()
                        } label: {
                            Image(systemName: "arrow.backward")
                                .font(.headline.weight(.semibold))
                                .foregroundStyle(palette.text)
                                .frame(width: 44, height: 44)
                                .background(Circle().fill(palette.surfaceTranslucent))
                                .overlay(Circle().stroke(palette.border, lineWidth: 1))
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(L10n.t("back"))

                        Text(L10n.t("ios_own_screen_title"))
                            .font(.title2.weight(.bold))
                            .foregroundStyle(palette.text)
                            .accessibilityAddTraits(.isHeader)
                    }

                    Text(L10n.t("own_lead"))
                        .font(.subheadline)
                        .foregroundStyle(palette.muted)

                    VStack(alignment: .leading, spacing: 8) {
                        Text(L10n.t("own_line"))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.text)

                        HStack(spacing: 10) {
                            Image(systemName: "link")
                                .foregroundStyle(palette.accent)
                            TextField("203.0.113.7:8000:user:pass", text: $inputText)
                                .privacySensitive()
                                .accessibilityLabel(L10n.t("own_line"))
                                .foregroundStyle(palette.text)
                                .autocorrectionDisabled()
                                #if canImport(UIKit)
                                .textInputAutocapitalization(.never)
                                #endif
                            Button {
                                pasteFromClipboard()
                            } label: {
                                Image(systemName: "doc.on.clipboard")
                                    .foregroundStyle(palette.accent)
                            }
                            .accessibilityLabel(L10n.t("ios_a11y_paste_link"))
                        }
                        .padding(.horizontal, 14)
                        .padding(.vertical, 14)
                        .background(RoundedRectangle(cornerRadius: 16).fill(palette.surfaceTranslucent))
                        .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.border, lineWidth: 1))
                    }

                    HStack(spacing: 12) {
                        Button {
                            _ = viewModel.importText(inputText, connectImmediately: true)
                        } label: {
                            Text(L10n.t("own_check"))
                                .font(.headline.weight(.bold))
                                .foregroundStyle(palette.isDark ? Color(hex: 0x062018) : .white)
                                .frame(maxWidth: .infinity)
                                .padding(.vertical, 16)
                                .background(Capsule().fill(palette.accent))
                                .shadow(color: palette.accent.opacity(0.32), radius: 14)
                        }
                        .buttonStyle(.plain)

                        Button {
                            showQRScanner = true
                        } label: {
                            Image(systemName: "qrcode.viewfinder")
                                .font(.title3.weight(.semibold))
                                .foregroundStyle(palette.text)
                                .frame(width: 54, height: 54)
                                .background(Circle().fill(palette.surfaceTranslucent))
                                .overlay(Circle().stroke(palette.border, lineWidth: 1))
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(L10n.t("ios_a11y_scan_qr"))
                    }

                    Button {
                        showFileImporter = true
                    } label: {
                        Text(L10n.t("add_file"))
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.text)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 8)
                    }
                    .buttonStyle(.plain)

                    if viewModel.ownServers.isEmpty, viewModel.subscriptions.isEmpty,
                       let image = palette.artwork("art_server") {
                        Image(uiImage: image)
                            .resizable().scaledToFit()
                            .frame(maxWidth: 210)
                            .frame(maxWidth: .infinity)
                            .accessibilityHidden(true)
                    }
                    if let banner = viewModel.statusBanner {
                        Text(banner)
                            .font(.caption)
                            .foregroundStyle(palette.accent)
                            .padding(.horizontal, 12)
                            .padding(.vertical, 8)
                            .background(RoundedRectangle(cornerRadius: 12).fill(palette.surfaceTranslucent))
                    }

                    if !viewModel.ownServers.isEmpty {
                        savedServersList
                    }

                    if !viewModel.subscriptions.isEmpty {
                        savedSubscriptionsList
                    }
                }
                .padding(.horizontal, 18)
                .padding(.top, 14)
                .padding(.bottom, 32)
                .frame(maxWidth: 560)
                .frame(maxWidth: .infinity)
            }
        }
        #if BROWSER
        .alert(item: $pendingSubscription) { entry in
            Alert(title: Text(L10n.t("subscription_ask", URL(string: entry.url)?.host ?? "")),
                  primaryButton: .default(Text(L10n.t("subscription_load"))) {
                      Task { await viewModel.refreshSubscription(entry) }
                  },
                  secondaryButton: .cancel(Text(L10n.t("cancel"))))
        }
        #endif
        #if BROWSER
        .onAppear {
            if let link = viewModel.pendingImport {
                inputText = link
                viewModel.pendingImport = nil
            }
        }
        #endif
        .sheet(isPresented: $showQRScanner) {
            QRScannerView(palette: palette) { scannedText in
                inputText = scannedText
                _ = viewModel.importText(scannedText, connectImmediately: false)
                showQRScanner = false
            }
        }
        #if canImport(UniformTypeIdentifiers)
        .fileImporter(isPresented: $showFileImporter, allowedContentTypes: [.plainText, .data]) { result in
            guard case .success(let url) = result else { return }
            let access = url.startAccessingSecurityScopedResource()
            defer { if access { url.stopAccessingSecurityScopedResource() } }
            guard let file = try? FileHandle(forReadingFrom: url) else {
                viewModel.statusBanner = L10n.t("error_file")
                return
            }
            defer { try? file.close() }
            if let data = try? file.read(upToCount: ShareLinkParser.maxInputBytes + 1),
               data.count <= ShareLinkParser.maxInputBytes,
               let text = String(data: data, encoding: .utf8) {
                inputText = text
                _ = viewModel.importText(text, connectImmediately: false)
            } else { viewModel.statusBanner = L10n.t("error_file") }
        }
        #endif
    }

    private var savedServersList: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(L10n.t("own_yours"))
                .font(.caption.weight(.semibold))
                .foregroundStyle(palette.muted)
            ForEach(viewModel.ownServers) { server in
                HStack(spacing: 10) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(server.title)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.text)
                            .lineLimit(1)
                        Text("\(server.proto.rawValue.uppercased()) · \(server.host):\(server.port)")
                            .font(.caption2)
                            .foregroundStyle(palette.muted)
                    }
                    Spacer()
                    Button {
                        let nextPin = viewModel.settings.pinnedServerID == server.id ? nil : server
                        viewModel.pinServer(nextPin)
                    } label: {
                        Image(systemName: viewModel.settings.pinnedServerID == server.id ? "pin.fill" : "pin")
                            .foregroundStyle(viewModel.settings.pinnedServerID == server.id ? palette.accent : palette.muted)
                    }
                    .accessibilityLabel(L10n.t("key_use"))

                    Button {
                        viewModel.deleteServer(server)
                    } label: {
                        Image(systemName: "trash")
                            .foregroundStyle(palette.bad)
                    }
                    .accessibilityLabel(L10n.t("delete"))
                }
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 14).fill(palette.surfaceTranslucent))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(palette.border, lineWidth: 1))
            }
        }
    }

    private var savedSubscriptionsList: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(L10n.t("ios_subscription_added"))
                .font(.caption.weight(.semibold))
                .foregroundStyle(palette.muted)
            ForEach(viewModel.subscriptions) { sub in
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(sub.title)
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(palette.text)
                        Text(L10n.t("face_found", "\(sub.serverCount)"))
                            .font(.caption2)
                            .foregroundStyle(palette.muted)
                            .lineLimit(1)
                    }
                    Spacer()
                    Button {
                        #if BROWSER
                        pendingSubscription = sub
                        #else
                        Task { await viewModel.refreshSubscription(sub) }
                        #endif
                    } label: {
                        Image(systemName: "arrow.clockwise")
                            .foregroundStyle(palette.accent)
                    }
                    .accessibilityLabel(L10n.t("ios_subscription_refresh"))

                    Button {
                        viewModel.deleteSubscription(sub)
                    } label: {
                        Image(systemName: "trash")
                            .foregroundStyle(palette.bad)
                    }
                    .accessibilityLabel(L10n.t("delete"))
                }
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 14).fill(palette.surfaceTranslucent))
                .overlay(RoundedRectangle(cornerRadius: 14).stroke(palette.border, lineWidth: 1))
            }
        }
    }

    private func pasteFromClipboard() {
        #if canImport(UIKit)
        if let value = UIPasteboard.general.string, !value.isEmpty {
            inputText = value
        } else {
            viewModel.statusBanner = L10n.t("clipboard_empty")
        }
        #endif
    }
}
