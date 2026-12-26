// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import Darwin

enum BrowserAddress {
    static func site(_ url: URL?) -> String? {
        guard var host = url?.host?.lowercased() else { return nil }
        while host.hasSuffix(".") { host.removeLast() }
        return host.isEmpty ? nil : host
    }

    // Foundation can connect directly to localhost even with proxy failover disabled.
    static func localDevice(_ url: URL) -> Bool {
        guard var host = url.host(percentEncoded: false)?.lowercased() else { return true }
        while host.hasSuffix(".") { host.removeLast() }
        if host.isEmpty || host == "localhost" || host.hasSuffix(".localhost") { return true }
        var ipv4 = in_addr()
        if inet_aton(host, &ipv4) != 0 {
            let value = UInt32(bigEndian: ipv4.s_addr)
            return value == 0 || value >> 24 == 127
        }
        if host.hasPrefix("["), host.hasSuffix("]") {
            host = String(host.dropFirst().dropLast())
        }
        host = String(host.prefix { $0 != "%" })
        var ipv6 = in6_addr()
        guard inet_pton(AF_INET6, host, &ipv6) == 1 else { return false }
        let bytes = withUnsafeBytes(of: ipv6) { Array($0) }
        guard bytes.prefix(10).allSatisfy({ $0 == 0 }) else { return false }
        let mapped = (bytes[10] == 255 && bytes[11] == 255) || (bytes[10] == 0 && bytes[11] == 0)
        return mapped && (bytes[12] == 127 || (bytes[12...14].allSatisfy { $0 == 0 } && bytes[15] <= 1))
    }

    // WebKit normalizes numeric addresses before applying content rules.
    static let deviceFilters = [
        #"^[a-z]+://([^/]*@)?([^/]+\.)?localhost\.*[:/]"#,
        #"^[a-z]+://([^/]*@)?127\.[0-9.]+[:/]"#,
        #"^[a-z]+://([^/]*@)?0\.0\.0\.0[:/]"#,
        #"^[a-z]+://([^/]*@)?\[::1?\]"#,
        #"^[a-z]+://([^/]*@)?\[::(ffff:)?7f[0-9a-f][0-9a-f]:"#,
        #"^[a-z]+://([^/]*@)?\[::ffff:0:[01]\]"#
    ]

    static func allowed(_ url: URL) -> Bool {
        guard url.absoluteString.utf8.count <= 8192, ["https", "http"].contains(url.scheme?.lowercased()),
              let host = url.host, !host.isEmpty, host.utf8.count <= 253,
              !localDevice(url), url.user == nil, url.password == nil, (1...65535).contains(url.port ?? 443) else { return false }
        return true
    }

    static func parse(_ text: String) -> URL? {
        guard text.utf8.count <= 8192 else { return nil }
        let input = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !input.isEmpty else { return nil }
        let authority = input.prefix { !"/?#".contains($0) }
        let hasScheme = authority.hasSuffix(":") && input.hasPrefix(authority + "//")
        if hasScheme || (!input.contains(where: \.isWhitespace) && (authority.contains(".") || authority.hasPrefix("["))) {
            let value = hasScheme ? input : "https://" + input
            guard let url = URL(string: value), allowed(url) else { return nil }
            return url
        }
        guard !authority.contains(":"), !authority.contains("@") else { return nil }
        guard var search = URLComponents(string: "https://duckduckgo.com/") else { return nil }
        search.queryItems = [URLQueryItem(name: "q", value: input)]
        // Search forms decode a literal plus as a space.
        search.percentEncodedQuery = search.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
        guard let url = search.url, allowed(url) else { return nil }
        return url
    }
}

struct BrowserPreferences: Codable, Equatable {
    var bookmarks: [URL] = []
    var countries: [String: String] = [:]
    var blockAds = false
    static let maxEntries = 128
    static let key = "browser-preferences-v1"

    var filters: [String] {
        guard blockAds else { return BrowserAddress.deviceFilters }
        let hosts = ["doubleclick.net", "googleadservices.com", "googlesyndication.com",
                     "google-analytics.com", "adservice.google.com", "googletagservices.com",
                     "amazon-adsystem.com", "adnxs.com", "scorecardresearch.com", "taboola.com", "outbrain.com"]
        return BrowserAddress.deviceFilters + hosts.map {
            "^https?://([^/]+\\.)?" + $0.replacingOccurrences(of: ".", with: "\\.") + "[:/]"
        }
    }

    func encodedFilters() throws -> String {
        let rules = filters.map { ["trigger": ["url-filter": $0], "action": ["type": "block"]] }
        return String(decoding: try JSONSerialization.data(withJSONObject: rules), as: UTF8.self)
    }

    static func load(_ store: any SecureKeyValueStore) -> Self {
        guard let data = store.read(key: key), data.count <= 2_500_000,
              let value = try? JSONDecoder().decode(Self.self, from: data),
              value.bookmarks.count <= maxEntries, value.countries.count <= maxEntries,
              value.bookmarks.allSatisfy(BrowserAddress.allowed),
              Set(value.bookmarks).count == value.bookmarks.count,
              value.countries.allSatisfy({ host, code in
                  !host.isEmpty && host.utf8.count <= 253 && code.utf8.count == 2 &&
                      code.utf8.allSatisfy { (65...90).contains($0) }
              }) else { return Self() }
        return value
    }

    func save(_ store: any SecureKeyValueStore) throws {
        try store.write(key: Self.key, data: JSONEncoder().encode(self))
    }

    func country(for url: URL?, fallback: String?) -> String? {
        guard let host = BrowserAddress.site(url) else { return fallback }
        return countries[host] ?? fallback
    }

    mutating func setCountry(_ code: String?, for url: URL?) -> Bool {
        guard let host = BrowserAddress.site(url),
              code == nil || countries[host] != nil || countries.count < Self.maxEntries else { return false }
        countries[host] = code
        return true
    }
}

struct BrowserTab: Identifiable {
    let id = UUID()
    let isPrivate: Bool
    var url: URL?
    private(set) var history: [URL] = []
    // Kept only in memory. Closing a private tab also removes its site choices.
    var privatePreferences = BrowserPreferences()

    init(isPrivate: Bool = false) { self.isPrivate = isPrivate }

    mutating func visit(_ next: URL) {
        guard BrowserAddress.allowed(next), next != url else { return }
        if let url { history = Array((history + [url]).suffix(64)) }
        url = next
    }

    mutating func back() {
        if let previous = history.popLast() { url = previous }
    }
}
