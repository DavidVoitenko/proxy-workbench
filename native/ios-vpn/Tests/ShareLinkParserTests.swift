// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import XCTest
@testable import WorkbenchVPN

final class ShareLinkParserTests: XCTestCase {
    func testParsesAllSupportedProtocolsAndSubscription() {
        let vmessPayload = Data("""
        {"v":"2","ps":"🇫🇷 France 180 ms","add":"fr.example.org","port":"443","id":"11111111-1111-1111-1111-111111111111","net":"ws","tls":"tls","sni":"fr.example.org","path":"/ws"}
        """.utf8).base64EncodedString()

        let input = """
        Here are my links:
        vless://22222222-2222-2222-2222-222222222222@de.example.org:443?security=reality&sni=example.com&pbk=PUBKEY&sid=abcd&fp=chrome#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2090%20ms
        vmess://\(vmessPayload)
        trojan://secret@nl.example.org:443?sni=nl.example.org#%F0%9F%87%B3%F0%9F%87%B1%20Netherlands%20110%20ms
        ss://YWVzLTI1Ni1nY206cGFzc3dvcmQ=@us.example.org:8388#%F0%9F%87%BA%F0%9F%87%B8%20USA%20140%20ms
        socks5://user:pass@socks.example.org:1080#HomeSocks
        203.0.113.7:8000:alice:bob
        https://example.org/sub/list
        http://insecure.example.org/sub
        """

        let parsed = ShareLinkParser.parse(input, origin: .own)
        XCTAssertEqual(parsed.servers.count, 6)
        XCTAssertEqual(parsed.subscriptionURLs, ["https://example.org/sub/list"])
        XCTAssertGreaterThanOrEqual(parsed.rejectedCount, 1) // insecure http subscription rejected

        let vless = parsed.servers.first { $0.proto == .vless }
        XCTAssertEqual(vless?.countryCode, "DE")
        XCTAssertEqual(vless?.delayMs, 90)
        XCTAssertEqual(vless?.options["pbk"], "PUBKEY")

        let vmess = parsed.servers.first { $0.proto == .vmess }
        XCTAssertEqual(vmess?.countryCode, "FR")
        XCTAssertEqual(vmess?.options["type"], "ws")

        let ss = parsed.servers.first { $0.proto == .shadowsocks }
        XCTAssertEqual(ss?.options["cipher"], "aes-256-gcm")
        XCTAssertEqual(ss?.countryCode, "US")
    }

    func testParsesBase64SubscriptionPayloadAndDeduplicates() {
        let raw = "trojan://p1@one.example.org:443#One\ntrojan://p1@one.example.org:443#Dup\ntrojan://p2@two.example.org:443#Two\n"
        let b64 = Data(raw.utf8).base64EncodedString()
        let parsed = ShareLinkParser.parse(b64, origin: .subscription)
        XCTAssertEqual(parsed.servers.count, 2)
    }

    func testRejectsOversizedInput() {
        let huge = String(repeating: "a", count: ShareLinkParser.maxInputBytes + 10)
        let parsed = ShareLinkParser.parse(huge)
        XCTAssertTrue(parsed.servers.isEmpty)
        XCTAssertEqual(parsed.rejectedCount, 1)
    }

    func testXrayAndHevConfigBuilderMemoryLimitsAndPlaintextGuard() throws {
        let stranger = ServerNode(
            proto: .vless,
            title: "Public DE",
            host: "de.example.org",
            port: 443,
            countryCode: "DE",
            origin: .publicList,
            options: ["uuid": "abc", "security": "reality", "sni": "example.com", "pbk": "PK"]
        )
        let jsonText = try XrayConfigBuilder.buildXrayJSON(for: stranger, allowPlaintextOnStrangers: false)
        let obj = try JSONSerialization.jsonObject(with: Data(jsonText.utf8)) as! [String: Any]
        let routing = obj["routing"] as! [String: Any]
        let rules = routing["rules"] as! [[String: Any]]
        XCTAssertEqual(rules.count, 1)
        XCTAssertEqual(rules.first?["outboundTag"] as? String, "block")

        let ownJSON = try XrayConfigBuilder.buildXrayJSON(for: ServerNode(proto: .trojan, title: "Own", host: "own.example.org", port: 443, origin: .own))
        let ownObj = try JSONSerialization.jsonObject(with: Data(ownJSON.utf8)) as! [String: Any]
        let ownRules = (ownObj["routing"] as! [String: Any])["rules"] as! [[String: Any]]
        XCTAssertTrue(ownRules.isEmpty)

        let yaml = XrayConfigBuilder.buildHevTunnelYAML()
        XCTAssertTrue(yaml.contains("task-stack-size: 20480"))
        XCTAssertTrue(yaml.contains("tcp-buffer-size: 65536"))
        XCTAssertTrue(yaml.contains("port: \(XrayConfigBuilder.localSocksPort)"))
    }
    func testBoundedSubscriptionImportsAndSafeHTTPSProxy() throws {
        let many = (1...80).map { "https://example.invalid/\($0)" }.joined(separator: "\n")
        XCTAssertEqual(ShareLinkParser.parse(many).subscriptionURLs.count, ShareLinkParser.maxSubscriptions)
        let long = "trojan://test@example.invalid:443#" + String(repeating: "a", count: ShareLinkParser.maxLinkBytes)
        XCTAssertNil(ShareLinkParser.parseShareLink(long))
        let proxy = try XCTUnwrap(ShareLinkParser.parseShareLink("https://test:demo@example.invalid:443"))
        let config = try XrayConfigBuilder.buildXrayJSON(for: proxy)
        XCTAssertTrue(config.contains(#""security":"tls""#))
        XCTAssertTrue(XrayConfigBuilder.buildHevTunnelYAML().contains("max-session-count: 64"))
    }
}
