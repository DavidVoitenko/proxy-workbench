// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import CryptoKit
import Foundation
import XCTest
@testable import WorkbenchVPN

final class SignedListVerifierTests: XCTestCase {
    private let sampleKey = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"
    private let madeDate = SignedListVerifier.parseISO8601UTC("2026-12-23T18:00:00Z")!

    private func loadFixture() throws -> Data {
        let bundle = Bundle(for: SignedListVerifierTests.self)
        if let url = bundle.url(forResource: "signed_list", withExtension: "txt", subdirectory: "Fixtures")
            ?? bundle.url(forResource: "signed_list", withExtension: "txt") {
            return try Data(contentsOf: url)
        }
        // Fallback when executed from host macOS Swift test runner.
        let path = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .appendingPathComponent("Fixtures/signed_list.txt")
        return try Data(contentsOf: path)
    }

    func testValidSignedListAndTruncation() throws {
        let raw = try loadFixture()
        let nl = raw.firstRange(of: Data([0x0A]))!
        let body = Data(raw[nl.upperBound...])

        let sure = SignedListVerifier.proved(path: "fresh.txt", raw: raw, keys: [sampleKey])
        XCTAssertEqual(sure, body)
        XCTAssertTrue(SignedListVerifier.signedWhole(raw: raw, sure: body, now: madeDate.addingTimeInterval(3600)))
        XCTAssertTrue(SignedListVerifier.signedWhole(raw: raw, sure: body, now: madeDate.addingTimeInterval(-48 * 3600)))
        XCTAssertFalse(SignedListVerifier.signedWhole(raw: raw, sure: body, now: madeDate.addingTimeInterval(30 * 86400)))

        // Truncated trailing block still yields the verified 50-line prefix, but is not marked whole.
        let cut = raw.prefix(raw.count * 2 / 3)
        let partial = SignedListVerifier.proved(path: "fresh.txt", raw: Data(cut), keys: [sampleKey])
        XCTAssertNotNil(partial)
        XCTAssertGreaterThan(partial!.count, 0)
        XCTAssertTrue(body.starts(with: partial!))
        XCTAssertEqual(partial!.filter { $0 == 0x0A }.count % 50, 0)
        XCTAssertFalse(SignedListVerifier.signedWhole(raw: raw, sure: partial!, now: madeDate.addingTimeInterval(3600)))
    }

    func testRejectsTamperedOrWrongPathOrWrongKey() throws {
        let raw = try loadFixture()
        let nl = raw.firstRange(of: Data([0x0A]))!
        let body = Data(raw[nl.upperBound...])

        // No signature header
        XCTAssertNil(SignedListVerifier.proved(path: "fresh.txt", raw: body, keys: [sampleKey]))
        // Wrong list path
        XCTAssertNil(SignedListVerifier.proved(path: "servers/DE.txt", raw: raw, keys: [sampleKey]))
        // Wrong public key
        XCTAssertNil(SignedListVerifier.proved(path: "fresh.txt", raw: raw, keys: SignedListVerifier.defaultKeys))

        // Tamper a byte in the middle block (must fail completely, not truncate).
        var tampered = raw
        tampered[nl.upperBound + 5] ^= 0x01
        XCTAssertNil(SignedListVerifier.proved(path: "fresh.txt", raw: tampered, keys: [sampleKey]))
    }

    func testSignedPathMatching() {
        XCTAssertNil(SignedListVerifier.signedPath(for: "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt"))
        XCTAssertEqual(SignedListVerifier.signedPath(for: "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt"), "fresh.txt")
        XCTAssertEqual(SignedListVerifier.signedPath(for: "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/DE.txt"), "servers/DE.txt")
        XCTAssertNil(SignedListVerifier.signedPath(for: "https://cdn.jsdelivr.net/gh/somebody/lists@main/fresh.txt"))
        XCTAssertNil(SignedListVerifier.signedPath(for: "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt"))
    }

    func testManifestEd25519Verification() {
        let priv = Curve25519.Signing.PrivateKey()
        let pubHex = priv.publicKey.rawRepresentation.map { String(format: "%02x", $0) }.joined()
        let fileData = Data("{\"schema\":1}\n".utf8)
        let digest = SignedListVerifier.sha256Hex(fileData)
        let manifest = Data("version 1\ntime 2026-12-26T10:00:00Z\n\(digest) \(fileData.count) fresh.json\n".utf8)
        let signature = try! priv.signature(for: manifest)
        let sigData = Data((signature.base64EncodedString() + "\n").utf8)
        let now = SignedListVerifier.parseISO8601UTC("2026-12-26T12:00:00Z")!

        XCTAssertTrue(SignedListVerifier.verifyManifest(
            manifestData: manifest,
            signatureData: sigData,
            filePath: "fresh.json",
            fileData: fileData,
            keys: [pubHex],
            now: now
        ))

        // Tampered file fails
        XCTAssertFalse(SignedListVerifier.verifyManifest(
            manifestData: manifest,
            signatureData: sigData,
            filePath: "fresh.json",
            fileData: Data("{\"schema\":2}\n".utf8),
            keys: [pubHex],
            now: now
        ))

        // Stale manifest fails
        XCTAssertFalse(SignedListVerifier.verifyManifest(
            manifestData: manifest,
            signatureData: sigData,
            filePath: "fresh.json",
            fileData: fileData,
            keys: [pubHex],
            now: now.addingTimeInterval(5 * 86400)
        ))
    }
}
