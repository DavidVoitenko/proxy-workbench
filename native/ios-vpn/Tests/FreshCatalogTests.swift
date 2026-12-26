// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import CryptoKit
import Foundation
import XCTest
@testable import WorkbenchVPN

private final class MockHTTPFetcher: HTTPFetching, @unchecked Sendable {
    var responses: [String: Result<Data, Error>] = [:]
    var requestedURLs: [String] = []

    func fetch(url: URL, maxBytes: Int, timeout: TimeInterval) async throws -> Data {
        requestedURLs.append(url.absoluteString)
        guard let result = responses[url.absoluteString] else {
            throw FreshCatalogError.unavailable
        }
        let data = try result.get()
        if data.count > maxBytes {
            throw FreshCatalogError.payloadTooLarge
        }
        return data
    }
}

final class FreshCatalogTests: XCTestCase {
    func testParsesValidFreshJSON() throws {
        let json = """
        {
          "schema": 1,
          "checked_at": "2026-12-26T09:00:00Z",
          "asked": 4000,
          "opened": 600,
          "answered": 320,
          "published": 180,
          "countries": {"US": 42, "DE": 30, "FR": 18},
          "median_ms": {"US": 120, "DE": 190, "FR": 150},
          "median_kbps": {"US": 8000, "DE": 5000, "FR": 6200},
          "median_life_h": {"US": 12, "DE": 8, "FR": 10}
        }
        """
        let summary = try FreshCatalogClient.parseFreshJSON(Data(json.utf8))
        XCTAssertEqual(summary.schema, 1)
        XCTAssertEqual(summary.published, 180)
        XCTAssertEqual(summary.countries.map(\.code), ["US", "FR", "DE"])
        XCTAssertEqual(summary.countries.first?.listedCount, 42)
    }

    func testRejectsUnsupportedSchemaAndOversizePayload() {
        XCTAssertThrowsError(try FreshCatalogClient.parseFreshJSON(Data("{\"schema\":99}".utf8))) { err in
            XCTAssertEqual(err as? FreshCatalogError, .unsupportedSchema(99))
        }
        let huge = Data(repeating: 0x20, count: FreshCatalogClient.maxJSONBytes + 1)
        XCTAssertThrowsError(try FreshCatalogClient.parseFreshJSON(huge)) { err in
            XCTAssertEqual(err as? FreshCatalogError, .payloadTooLarge)
        }
    }

    func testConsentGateBlocksAllNetworkCalls() async {
        let mock = MockHTTPFetcher()
        let client = FreshCatalogClient(fetcher: mock)
        do {
            _ = try await client.loadSummary(consent: false)
            XCTFail("Expected consentRequired")
        } catch let err as FreshCatalogError {
            XCTAssertEqual(err, .consentRequired)
        } catch {
            XCTFail("Unexpected error: \(error)")
        }
        XCTAssertTrue(mock.requestedURLs.isEmpty)
    }

    func testMirrorSignatureEnforcementAndFallback() async throws {
        let mock = MockHTTPFetcher()
        let priv = Curve25519.Signing.PrivateKey()
        let pubHex = priv.publicKey.rawRepresentation.map { String(format: "%02x", $0) }.joined()

        let line = "trojan://pass@de1.example.org:443#%F0%9F%87%A9%F0%9F%87%AA%20Germany%20110%20ms\n"
        let body = Data(line.utf8)
        let hashHex = SHA256.hash(data: body).prefix(16).map { String(format: "%02x", $0) }.joined()
        let headMsg = "# signed 1 fresh.txt 2026-12-26T10:00:00Z 50 \(hashHex)"
        let sigB64 = try priv.signature(for: Data(headMsg.utf8)).base64EncodedString()
        let signedPayload = Data("\(headMsg) \(sigB64)\n".utf8) + body

        let badMirror = "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt"
        let goodMirror = "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt"

        mock.responses[badMirror] = .success(Data("trojan://evil@evil.example.org:443#fake\n".utf8))
        mock.responses[goodMirror] = .success(signedPayload)

        let now = SignedListVerifier.parseISO8601UTC("2026-12-26T12:00:00Z")!
        let client = FreshCatalogClient(fetcher: mock, keys: [pubHex], now: { now })
        let servers = try await client.loadServerList(consent: true, urls: [badMirror, goodMirror])
        XCTAssertEqual(servers.count, 1)
        XCTAssertEqual(servers.first?.host, "de1.example.org")
        XCTAssertEqual(servers.first?.countryCode, "DE")
        XCTAssertEqual(servers.first?.origin, .publicList)
    }

    func testRejectsInsecureHTTPSubscriptionAndListURL() async {
        let mock = MockHTTPFetcher()
        let client = FreshCatalogClient(fetcher: mock)
        do {
            _ = try await client.loadServerList(consent: true, urls: ["http://example.org/fresh.txt"])
            XCTFail("Expected insecureURL")
        } catch let err as FreshCatalogError {
            XCTAssertEqual(err, .insecureURL)
        } catch {
            XCTFail("Unexpected error: \(error)")
        }
    }

    func testLoadSubscriptionEnforcesHTTPSAndParsesBase64() async throws {
        let mock = MockHTTPFetcher()
        let subURL = "https://example.org/sub/feed"
        let raw = "trojan://pass@sub1.example.org:443#SubOne\ntrojan://pass@sub2.example.org:443#SubTwo\n"
        mock.responses[subURL] = .success(Data(Data(raw.utf8).base64EncodedString().utf8))

        let client = FreshCatalogClient(fetcher: mock)
        let nodes = try await client.loadSubscription(url: subURL)
        XCTAssertEqual(nodes.count, 2)
        XCTAssertEqual(nodes.first?.origin, .subscription)

        do {
            _ = try await client.loadSubscription(url: "http://example.org/sub/feed")
            XCTFail("Expected insecureURL")
        } catch let err as FreshCatalogError {
            XCTAssertEqual(err, .insecureURL)
        }
    }
    func testRejectsUnsignedUnrecognizedListAndBooleanSchema() async {
        XCTAssertThrowsError(try FreshCatalogClient.parseFreshJSON(Data(#"{"schema":true}"#.utf8)))
        let mock = MockHTTPFetcher()
        let url = "https://example.invalid/list"
        mock.responses[url] = .success(Data("trojan://demo@server.invalid:443".utf8))
        do {
            _ = try await FreshCatalogClient(fetcher: mock).loadServerList(consent: true, urls: [url])
            XCTFail("Unverified public list")
        } catch { XCTAssertEqual(error as? FreshCatalogError, .signatureFailed) }
    }
}
