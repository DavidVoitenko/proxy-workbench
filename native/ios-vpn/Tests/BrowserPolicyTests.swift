// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import WebKit
import XCTest
@testable import WorkbenchVPN

final class BrowserPolicyTests: XCTestCase {
    let site = URL(string: "https://one.invalid/")!

    func testAddressSearchAndExternalSchemes() throws {
        XCTAssertEqual(BrowserAddress.parse("one.invalid/"), site)
        let query = try XCTUnwrap(BrowserAddress.parse("one & two"))
        XCTAssertEqual(query.host, "duckduckgo.com")
        XCTAssertEqual(URLComponents(url: query, resolvingAgainstBaseURL: false)?.queryItems?.first?.value, "one & two")
        for value in ["javascript:alert(1)", "file:///tmp/x", "data:text/html,test", "tel:123",
                      "https://user@example.com", "http://", "https://one.invalid:65536/", String(repeating: "a", count: 8193)] {
            XCTAssertNil(BrowserAddress.parse(value))
        }
    }

    func testPlusInSearchAndNestedURLsArePreserved() throws {
        let search = try XCTUnwrap(BrowserAddress.parse("C++ & C#"))
        let form = try XCTUnwrap(URLComponents(url: search, resolvingAgainstBaseURL: false)?.percentEncodedQuery)
        XCTAssertEqual(form.replacingOccurrences(of: "+", with: " ").removingPercentEncoding, "q=C++ & C#")
        XCTAssertEqual(BrowserAddress.parse("one.invalid/?next=https://two.invalid/")?.absoluteString,
                       "https://one.invalid/?next=https://two.invalid/")
    }

    // The device test bundle uses the tunnel app. BrowserProbe checks the browser on iOS.
    #if os(macOS)
    @MainActor
    func testWebKitReceivesOneProxyWithoutDirectFallback() {
        if #available(macOS 14, iOS 17, *) {
            let store = WKWebsiteDataStore.nonPersistent()
            XCTAssertTrue(store.proxyConfigurations.isEmpty)
            for endpoint in [BrowserProxy(), BrowserProxy()] {
                XCTAssertTrue(endpoint.install(in: store))
                XCTAssertEqual(store.proxyConfigurations.count, 1)
                XCTAssertEqual(store.proxyConfigurations.first?.allowFailover, false)
                XCTAssertFalse(store.isPersistent)
            }
        }
    }
    #endif

    @MainActor
    func testWebKitCompilesBothFilterSettings() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: dir) }
        let store = try XCTUnwrap(WKContentRuleListStore(url: dir))
        for enabled in [false, true] {
            var preferences = BrowserPreferences()
            preferences.blockAds = enabled
            let list = try await store.compileContentRuleList(forIdentifier: enabled ? "ads" : "default",
                                                             encodedContentRuleList: preferences.encodedFilters())
            XCTAssertNotNil(list)
        }
    }

    func testNoDeviceLoopbackInBrowserOrDownload() throws {
        for host in ["localhost", "a.localhost.", "127.0.0.1", "127.1", "0177.1", "0x7f000001",
                     "2130706433", "0", "0.0.0.0", "[::]", "[::1]", "[::ffff:127.0.0.1]", "[::ffff:7f00:1]"] {
            let url = try XCTUnwrap(URL(string: "http://\(host):8989/direct"))
            XCTAssertFalse(BrowserAddress.allowed(url), host)
        }
        for host in ["127.example.org", "localhost.example.org", "192.0.2.1", "[2001:db8::1]"] {
            XCTAssertTrue(BrowserAddress.allowed(try XCTUnwrap(URL(string: "https://\(host)"))), host)
        }
    }

    func testAdsOnlyWhenSelectedAndDeviceProtectionSurvivesToggle() throws {
        var preferences = BrowserPreferences()
        let original = preferences.filters
        let ad = "https://ad.doubleclick.net:8443/path"
        func matches(_ url: String) -> Bool {
            preferences.filters.contains { url.range(of: $0, options: .regularExpression) != nil }
        }
        XCTAssertFalse(matches(ad))
        XCTAssertTrue(matches("http://127.0.0.1:8080/"))
        preferences.blockAds = true
        XCTAssertTrue(matches(ad))
        XCTAssertFalse(matches("https://notdoubleclick.net/"))
        XCTAssertFalse(matches("https://doubleclick.net.example/"))
        XCTAssertTrue(matches("http://localhost/"))
        preferences.blockAds = false
        XCTAssertEqual(preferences.filters, original)
        XCTAssertFalse(matches(ad))
        XCTAssertTrue(matches("http://localhost/"))
    }

    func testPrivateHistoryIsTabLocalAndBounded() {
        var tab = BrowserTab(isPrivate: true)
        tab.visit(site)
        tab.visit(site)
        XCTAssertTrue(tab.history.isEmpty)
        for i in 0...80 { tab.visit(site.appendingPathComponent(String(i))) }
        XCTAssertEqual(tab.history.count, 64)
        tab.back()
        XCTAssertEqual(tab.url?.lastPathComponent, "79")
        XCTAssertTrue(tab.isPrivate)
        XCTAssertNil(BrowserTab().url)
    }

    func testPrivateCountrySurvivesBackAndStaysInsideItsTab() {
        var tab = BrowserTab(isPrivate: true)
        tab.visit(site)
        XCTAssertTrue(tab.privatePreferences.setCountry("CA", for: tab.url))
        tab.visit(URL(string: "https://two.invalid/")!)
        XCTAssertNil(tab.privatePreferences.country(for: tab.url, fallback: nil))
        XCTAssertTrue(tab.privatePreferences.setCountry("FR", for: tab.url))
        tab.back()
        XCTAssertEqual(tab.privatePreferences.country(for: tab.url, fallback: nil), "CA")
        XCTAssertEqual(tab.privatePreferences.country(for: URL(string: "https://ONE.invalid./"), fallback: nil), "CA")
        XCTAssertTrue(BrowserTab(isPrivate: true).privatePreferences.countries.isEmpty)
        XCTAssertTrue(tab.privatePreferences.setCountry(nil, for: tab.url))
        XCTAssertNil(tab.privatePreferences.country(for: tab.url, fallback: nil))
    }

    func testSiteCountryLimitStillAllowsChangesAndRemoval() {
        var settings = BrowserPreferences()
        for i in 0..<BrowserPreferences.maxEntries {
            XCTAssertTrue(settings.setCountry("FR", for: URL(string: "https://site\(i).invalid/")))
        }
        XCTAssertFalse(settings.setCountry("CA", for: site))
        let first = URL(string: "https://site0.invalid/")
        XCTAssertTrue(settings.setCountry("CA", for: first))
        XCTAssertTrue(settings.setCountry(nil, for: first))
        XCTAssertTrue(settings.setCountry("CA", for: site))
    }

    func testCountryIsExactAndRemovingRuleRestoresDefault() throws {
        let store = InMemorySecureStore()
        let original = BrowserPreferences.load(store)
        XCTAssertFalse(original.blockAds)
        var preferences = original
        preferences.countries["one.invalid"] = "CA"
        preferences.bookmarks = [site]
        preferences.blockAds = true
        try preferences.save(store)
        XCTAssertEqual(BrowserPreferences.load(store), preferences)
        XCTAssertEqual(preferences.country(for: site, fallback: "FR"), "CA")
        XCTAssertEqual(preferences.country(for: URL(string: "https://sub.one.invalid"), fallback: "FR"), "FR")
        preferences.countries["one.invalid"] = nil
        preferences.blockAds = false
        preferences.bookmarks = []
        XCTAssertEqual(preferences.country(for: site, fallback: "FR"), "FR")
        try preferences.save(store)
        XCTAssertEqual(BrowserPreferences.load(store), original)
        preferences.bookmarks = [URL(string: "file:///tmp/no")!]
        try preferences.save(store)
        XCTAssertEqual(BrowserPreferences.load(store), original)
        try store.write(key: BrowserPreferences.key, data: Data(repeating: 0, count: 2_500_001))
        XCTAssertEqual(BrowserPreferences.load(store), original)
    }

    func testPinnedXraySingleServerSettingsForBrowserAndTunnel() throws {
        for proto in ServerProtocol.allCases {
            let node = ServerNode(proto: proto, title: "", host: "server.invalid", port: 8443,
                                  options: ["uuid": "test", "username": "test", "password": "example"])
            for proxy in [nil, BrowserProxy()] {
                let text = try XrayConfigBuilder.buildXrayJSON(for: node, browserProxy: proxy)
                let json = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any])
                let outputs = try XCTUnwrap(json["outbounds"] as? [[String: Any]])
                let settings = try XCTUnwrap(outputs[0]["settings"] as? [String: Any])
                XCTAssertNil(settings["servers"])
                XCTAssertNil(settings["vnext"])
                XCTAssertEqual(settings["address"] as? String, node.host)
                XCTAssertEqual(settings["port"] as? Int, node.port)
                switch proto {
                case .socks5, .http:
                    XCTAssertEqual(settings["user"] as? String, "test")
                    XCTAssertEqual(settings["pass"] as? String, "example")
                case .vmess, .vless:
                    XCTAssertEqual(settings["id"] as? String, "test")
                case .trojan, .shadowsocks:
                    XCTAssertEqual(settings["password"] as? String, "example")
                }
            }
        }
    }

    func testBrowserOnlyHasAuthenticatedLoopbackNoDirectOrUDP() throws {
        let node = ServerNode(proto: .trojan, title: "", host: "proxy.invalid", port: 443, origin: .publicList)
        let endpoint = BrowserProxy()
        let next = BrowserProxy()
        XCTAssertNotEqual(endpoint.password, next.password)
        XCTAssertTrue((49152...65535).contains(endpoint.port))
        if #available(macOS 14, iOS 17, *) {
            XCTAssertFalse(endpoint.configuration.allowFailover)
            let session = endpoint.session(timeout: 2)
            defer { session.invalidateAndCancel() }
            XCTAssertEqual(session.configuration.proxyConfigurations.count, 1)
            XCTAssertFalse(session.configuration.proxyConfigurations[0].allowFailover)
        }
        let text = try XrayConfigBuilder.buildXrayJSON(for: node, browserProxy: endpoint)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any])
        let inputs = try XCTUnwrap(json["inbounds"] as? [[String: Any]])
        XCTAssertEqual(inputs.count, 1)
        XCTAssertEqual(inputs[0]["listen"] as? String, "127.0.0.1")
        XCTAssertEqual(inputs[0]["port"] as? Int, Int(endpoint.port))
        let settings = try XCTUnwrap(inputs[0]["settings"] as? [String: Any])
        XCTAssertEqual(settings["auth"] as? String, "password")
        XCTAssertEqual(settings["udp"] as? Bool, false)
        let account = try XCTUnwrap((settings["accounts"] as? [[String: String]])?.first)
        XCTAssertTrue(account["user"] == endpoint.username && account["pass"] == endpoint.password)
        let outputs = try XCTUnwrap(json["outbounds"] as? [[String: Any]])
        XCTAssertEqual(outputs.compactMap { $0["protocol"] as? String }, ["trojan", "blackhole"])
        XCTAssertEqual((json["routing"] as? [String: Any])?["domainStrategy"] as? String, "AsIs")
        let vpn = try XrayConfigBuilder.buildXrayJSON(for: node)
        XCTAssertTrue(vpn.contains("noauth"))
        XCTAssertFalse(vpn.contains(endpoint.password))
    }
}
