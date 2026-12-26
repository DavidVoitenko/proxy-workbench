// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI
import WebKit

private struct PageView: UIViewRepresentable {
    let view: WKWebView
    func makeUIView(context: Context) -> WKWebView { view }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

struct BrowserScope: View {
    @ObservedObject var model: AppViewModel
    let palette: PWPalette

    var body: some View {
        VStack(spacing: 4) {
            Text(L10n.t("browser_scope")).foregroundStyle(palette.text)
            Button(L10n.t("browser_profile")) {
                model.selectedTab = .browser
                model.browser.visit(URL(string: "https://proxyworkbench.com/iphone.html")!)
            }
            .foregroundStyle(palette.accent)
        }
        .font(.subheadline)
        .multilineTextAlignment(.center)
        .padding(10)
        .frame(maxWidth: .infinity)
        .background(palette.surfaceTranslucent, in: RoundedRectangle(cornerRadius: 16))
    }
}

struct BrowserView: View {
    @ObservedObject var model: AppViewModel
    @ObservedObject var session: BrowserSession
    let palette: PWPalette
    @ViewState private var sheet: BrowserSheet?
    @FocusState private var editing: Bool

    enum BrowserSheet: String, Identifiable {
        case tabs, bookmarks, country
        var id: String { rawValue }
        var title: String { L10n.t("browser_" + rawValue) }
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 6) {
                Button { session.back() } label: { Image(systemName: "chevron.backward") }
                    .frame(minWidth: 32, minHeight: 44)
                    .disabled(session.tab.history.isEmpty)
                    .accessibilityLabel(L10n.t("back"))
                HStack(spacing: 6) {
                    if session.tab.isPrivate {
                        Image(systemName: "theatermasks.fill").accessibilityLabel(L10n.t("browser_private"))
                    }
                    TextField(L10n.t("browser_address"), text: $session.address)
                        .focused($editing)
                        .keyboardType(.webSearch)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .privacySensitive()
                        .submitLabel(.go)
                        .onSubmit { session.submit() }
                        .onChange(of: session.address) { _, value in
                            if value.utf8.count > 8192 { session.address = String(value.prefix(2048)) }
                        }
                    Button {
                        if editing { session.address = "" } else { session.navigate() }
                    } label: {
                        Image(systemName: editing ? "xmark.circle.fill" : "arrow.clockwise")
                    }
                    .accessibilityLabel(L10n.t(editing ? "field_clear" : "browser_reload"))
                }
                .padding(10)
                .background(palette.surfaceTranslucent, in: RoundedRectangle(cornerRadius: 16))
                Button { sheet = .tabs } label: {
                    Text("\(session.tabs.count)").font(.subheadline.bold()).frame(minWidth: 26, minHeight: 26)
                        .overlay(RoundedRectangle(cornerRadius: 7).stroke(lineWidth: 1.6))
                }
                .frame(minWidth: 36, minHeight: 44)
                .accessibilityLabel(BrowserSheet.tabs.title)
                menu
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            if let error = session.error {
                Text(error).font(.footnote).foregroundStyle(palette.bad).padding(6)
            }
            if let view = session.web, session.ready {
                PageView(view: view).id(ObjectIdentifier(view))
            } else {
                ScrollView {
                    VStack(spacing: 18) {
                        Image(systemName: session.tab.isPrivate ? "theatermasks.fill" : "safari")
                            .font(.system(size: 48)).foregroundStyle(palette.accent)
                        Text(L10n.t(session.ready ? "browser_address" : "browser_wait"))
                            .font(.headline).multilineTextAlignment(.center)
                        if !session.ready {
                            if model.connectionState.isBusy { ProgressView() }
                            Button(L10n.t(session.connectLabel)) {
                                model.toggleConnection()
                            }
                            .buttonStyle(.borderedProminent)
                            .foregroundStyle(palette.background)
                        }
                        if !session.tab.isPrivate {
                            ForEach(session.preferences.bookmarks.prefix(8), id: \.self) { url in
                                Button(url.absoluteString) { session.visit(url) }
                                    .lineLimit(1).truncationMode(.middle)
                            }
                        }
                    }
                    .padding(24)
                    .frame(maxWidth: .infinity)
                }
                .frame(maxHeight: .infinity)
            }
            DownloadStatus(download: session.download)
            HStack {
                Button { sheet = .country } label: {
                    Label(session.siteCountry.map { L10n.countryName(for: $0) } ?? BrowserSheet.country.title,
                          systemImage: "globe")
                }
                .disabled(session.tab.url == nil)
                Spacer()
                Button { if let url = session.tab.url { session.bookmark(url) } } label: {
                    Image(systemName: session.isBookmarked ? "bookmark.fill" : "bookmark")
                }
                .accessibilityLabel(L10n.t(session.isBookmarked ? "delete" : "browser_bookmark"))
                .disabled(session.tab.url == nil)
                .frame(minWidth: 44, minHeight: 44)
                Button { session.newTab(isPrivate: session.tab.isPrivate) } label: { Image(systemName: "plus") }
                    .accessibilityLabel(L10n.t("browser_new"))
                    .disabled(session.tabs.count >= 16)
                    .frame(minWidth: 44, minHeight: 44)
            }
            .font(.subheadline.weight(.semibold))
            .padding(.horizontal, 16)
        }
        .foregroundStyle(palette.text)
        .background(palette.background)
        .tint(palette.accent)
        .sheet(item: $sheet) { item in
            NavigationStack {
                List { entries(item) }
                    .navigationTitle(item.title)
                    .navigationBarTitleDisplayMode(.inline)
                    .toolbar { Button(L10n.t("close")) { sheet = nil } }
            }
        }
        .confirmationDialog(L10n.t("update_download"), isPresented: Binding(
            get: { session.pendingDownload != nil }, set: { if !$0 { session.pendingDownload = nil } }
        ), presenting: session.pendingDownload) { url in
            Button(L10n.t("update_download")) { session.saveFile(url) }
            Button(L10n.t("cancel"), role: .cancel) {}
        } message: { url in Text(url.host ?? "") }
    }

    private var menu: some View {
        Menu {
            Button { session.newTab(isPrivate: true) } label: {
                Label(L10n.t("browser_private"), systemImage: "theatermasks")
            }.disabled(session.tabs.count >= 16)
            Button { sheet = .bookmarks } label: {
                Label(BrowserSheet.bookmarks.title, systemImage: "book.closed")
            }
            Button { if let url = session.tab.url { session.saveFile(url) } } label: {
                Label(L10n.t("update_download"), systemImage: "arrow.down.circle")
            }.disabled(!session.ready || session.tab.url == nil)
            Toggle(L10n.t("ads_title"), isOn: Binding(get: { session.preferences.blockAds }, set: session.setAds))
        } label: {
            Image(systemName: "ellipsis.circle").font(.title3).frame(width: 32, height: 44)
        }
        .accessibilityLabel(L10n.t("ios_tab_more"))
    }

    @ViewBuilder private func entries(_ item: BrowserSheet) -> some View {
        switch item {
        case .tabs:
            ForEach(session.tabs) { tab in
                HStack {
                    Button {
                        if let i = session.tabs.firstIndex(where: { $0.id == tab.id }) { session.select(i) }
                        sheet = nil
                    } label: {
                        Label(tab.url?.absoluteString ?? L10n.t("browser_new"),
                              systemImage: tab.isPrivate ? "theatermasks" : "globe")
                            .lineLimit(2).truncationMode(.middle)
                    }
                    Spacer()
                    if tab.id == session.tab.id { Image(systemName: "checkmark") }
                    Button { session.close(tab.id) } label: { Image(systemName: "xmark") }
                        .accessibilityLabel(L10n.t("close"))
                }
                .buttonStyle(.borderless)
            }
            Button(L10n.t("browser_new")) { session.newTab(isPrivate: false); sheet = nil }
                .disabled(session.tabs.count >= 16)
            Button(L10n.t("browser_private")) { session.newTab(isPrivate: true); sheet = nil }
                .disabled(session.tabs.count >= 16)
        case .bookmarks:
            ForEach(session.preferences.bookmarks, id: \.self) { url in
                Button(url.absoluteString) { session.visit(url); sheet = nil }
                    .lineLimit(2).truncationMode(.middle)
                    .swipeActions { Button(L10n.t("delete"), role: .destructive) { session.bookmark(url) } }
            }
        case .country:
            Section(session.tab.url?.host ?? "") {
                Button(L10n.t("browser_default")) { session.chooseCountry(nil); sheet = nil }
                ForEach(Array(Set(model.countries.map(\.code) + model.ownServers.compactMap(\.countryCode))).sorted(), id: \.self) { code in
                    Button("\(L10n.flagEmoji(for: code))  \(L10n.countryName(for: code))") {
                        session.chooseCountry(code)
                        sheet = nil
                    }
                }
            }
        }
    }
}

private struct DownloadStatus: View {
    @ObservedObject var download: BrowserDownload

    var body: some View {
        Group {
            if download.busy {
                HStack {
                    ProgressView()
                    Button(L10n.t("cancel")) { download.cancel() }
                }.padding(6)
            } else if download.failed {
                Button(L10n.t("error_file")) { download.failed = false }.font(.caption)
            } else {
                Color.clear.frame(height: 0)
            }
        }
        .sheet(isPresented: $download.exporting, onDismiss: download.cancel) {
            if let file = download.file { DownloadPicker(file: file) }
        }
    }
}
