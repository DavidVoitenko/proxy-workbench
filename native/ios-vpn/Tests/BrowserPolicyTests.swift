// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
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
