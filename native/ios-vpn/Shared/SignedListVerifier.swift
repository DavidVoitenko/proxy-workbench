// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import CryptoKit
import Foundation

/// Byte-for-byte compatible port of `native/android-vpn/engine/signed.go`
/// and `proxy_workbench/unblock/nodes/signed_list.py`.
public enum SignedListVerifier {
    /// GitHub publishes a fresh list every 3 hours; older mirror copies are treated as stale.
    public static let freshInterval: TimeInterval = 3 * 24 * 60 * 60

    /// Project Ed25519 public keys (hex-encoded, 32 bytes each). The second is the rotation backup.
    public static let defaultKeys: [String] = [
        "5c17fd1c5b7dd65399b428a45fb2413a8f8482d8c7f8febe8c2016ab551586b9",
        "0f5715a28186e765c98cbfc10b465622171488831e56ac52f8fb87f9614f96dc",
    ]

    private static let mirrorPattern = try! NSRegularExpression(
        pattern: #"^https://[^/]+/(?:gh/)?DavidVoitenko/proxy-workbench[@/]servers/((?:fresh|servers/[A-Z]{2})\.txt)$"#
    )
    private static let headerPattern = try! NSRegularExpression(
        pattern: #"^(# signed 1 (\S+) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (\d{1,4}) ([0-9a-f,]*)) ([A-Za-z0-9+/]{86}==)$"#
    )
    private static let manifestEntryPattern = try! NSRegularExpression(
        pattern: #"^([0-9a-f]{64}) (\d+) ([A-Za-z0-9_./-]+)$"#
    )
    private static let timestampPattern = try! NSRegularExpression(
        pattern: #"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$"#
    )

    /// Returns which signed list path a mirror URL represents, or nil when direct GitHub TLS applies.
    public static func signedPath(for url: String) -> String? {
        if url.hasPrefix("https://raw.githubusercontent.com/") {
            return nil
        }
        let range = NSRange(url.startIndex..<url.endIndex, in: url)
        guard let match = mirrorPattern.firstMatch(in: url, range: range),
              let pathRange = Range(match.range(at: 1), in: url) else {
            return nil
        }
        return String(url[pathRange])
    }

    /// Returns the verified prefix of `raw` without the header line, or nil if the signature/body is invalid.
    public static func proved(path: String, raw: Data, keys: [String] = defaultKeys) -> Data? {
        let newline = Data([0x0A])
        guard let nlRange = raw.firstRange(of: newline) else {
            // Single-line header with empty body is handled below.
            guard let head = parseHeader(raw), head.path == path, head.lines >= 1,
                  verifySignature(message: Data(head.message.utf8), signature: head.signature, keys: keys) else {
                return nil
            }
            return Data()
        }
        let firstLine = raw[raw.startIndex..<nlRange.lowerBound]
        let body = Data(raw[nlRange.upperBound...])

        guard let head = parseHeader(firstLine), head.path == path, head.lines >= 1 else {
            return nil
        }
        guard verifySignature(message: Data(head.message.utf8), signature: head.signature, keys: keys) else {
            return nil
        }

        let hashes = head.hashes
        var sure = 0
        var blockIndex = 0
        let bodyBytes = [UInt8](body)
        while sure < bodyBytes.count {
            var end = sure
            for _ in 0..<head.lines {
                if let next = bodyBytes[end...].firstIndex(of: 0x0A) {
                    end = next + 1
                } else {
                    end = bodyBytes.count
                    break
                }
            }
            if blockIndex >= hashes.count {
                return nil
            }
            let chunk = Data(bodyBytes[sure..<end])
            let digestHex = sha256HexPrefix16(chunk)
            if digestHex != hashes[blockIndex] {
                if end == bodyBytes.count {
                    // Clean network truncation on the trailing block.
                    break
                }
                return nil
            }
            sure = end
            blockIndex += 1
        }
        return Data(bodyBytes[0..<sure])
    }

    /// Returns true if `sure` contains every signed block and the header timestamp is within 3 days.
    public static func signedWhole(raw: Data, sure: Data, now: Date = Date()) -> Bool {
        let newline = Data([0x0A])
        let firstLine = raw.firstRange(of: newline).map { raw[raw.startIndex..<$0.lowerBound] } ?? raw[...]
        guard let head = parseHeader(firstLine), head.lines >= 1,
              let made = parseISO8601UTC(head.timestamp),
              now.timeIntervalSince(made) < freshInterval else {
            return false
        }
        let sureBytes = [UInt8](sure)
        var rows = sureBytes.reduce(0) { $0 + ($1 == 0x0A ? 1 : 0) }
        if !sureBytes.isEmpty && sureBytes.last != 0x0A {
            rows += 1
        }
        let expectedBlocks = head.hashes.count
        return (rows + head.lines - 1) / head.lines == expectedBlocks
    }

    /// Verifies `manifest.txt` + `manifest.sig` and confirms exact SHA-256 and byte size of `filePath`.
    public static func verifyManifest(
        manifestData: Data,
        signatureData: Data,
        filePath: String,
        fileData: Data,
        keys: [String] = defaultKeys,
        now: Date = Date()
    ) -> Bool {
        let sigText = String(decoding: signatureData, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        guard let sigBytes = Data(base64Encoded: sigText), sigBytes.count == 64 else {
            return false
        }
        guard verifySignature(message: manifestData, signature: sigBytes, keys: keys) else {
            return false
        }
        guard let text = String(data: manifestData, encoding: .utf8),
              text.hasSuffix("\n"),
              !text.contains("\r") else {
            return false
        }
        let lines = text.dropLast().split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        guard lines.count >= 2, lines[0] == "version 1", lines[1].hasPrefix("time ") else {
            return false
        }
        let stamp = String(lines[1].dropFirst(5))
        guard matchesFull(stamp, pattern: timestampPattern),
              let made = parseISO8601UTC(stamp),
              now.timeIntervalSince(made) < freshInterval else {
            return false
        }

        var prevPath: String?
        var targetMatch: (digest: String, size: Int)?
        for line in lines.dropFirst(2) {
            let range = NSRange(line.startIndex..<line.endIndex, in: line)
            guard let m = manifestEntryPattern.firstMatch(in: line, range: range),
                  let dRange = Range(m.range(at: 1), in: line),
                  let sRange = Range(m.range(at: 2), in: line),
                  let pRange = Range(m.range(at: 3), in: line),
                  let size = Int(line[sRange]) else {
                return false
            }
            let entryPath = String(line[pRange])
            if let prev = prevPath, entryPath <= prev {
                return false
            }
            prevPath = entryPath
            if entryPath == filePath {
                targetMatch = (String(line[dRange]), size)
            }
        }
        guard let expected = targetMatch, expected.size == fileData.count else {
            return false
        }
        let actualHex = sha256Hex(fileData)
        return actualHex == expected.digest
    }

    public static func verifySignature(message: Data, signature: Data, keys: [String] = defaultKeys) -> Bool {
        guard signature.count == 64 else { return false }
        for hexKey in keys {
            guard let rawKey = Data(hexString: hexKey), rawKey.count == 32,
                  let pubKey = try? Curve25519.Signing.PublicKey(rawRepresentation: rawKey) else {
                continue
            }
            if pubKey.isValidSignature(signature, for: message) {
                return true
            }
        }
        return false
    }

    private struct ParsedHeader {
        let message: String
        let path: String
        let timestamp: String
        let lines: Int
        let hashes: [String]
        let signature: Data
    }

    private static func parseHeader<S: DataProtocol>(_ lineData: S) -> ParsedHeader? {
        let data = Data(lineData)
        guard let line = String(data: data, encoding: .utf8) else { return nil }
        let range = NSRange(line.startIndex..<line.endIndex, in: line)
        guard let match = headerPattern.firstMatch(in: line, range: range),
              let msgRange = Range(match.range(at: 1), in: line),
              let pathRange = Range(match.range(at: 2), in: line),
              let tsRange = Range(match.range(at: 3), in: line),
              let linesRange = Range(match.range(at: 4), in: line),
              let hashesRange = Range(match.range(at: 5), in: line),
              let sigRange = Range(match.range(at: 6), in: line),
              let lines = Int(line[linesRange]),
              lines >= 1,
              let signature = Data(base64Encoded: String(line[sigRange])),
              signature.count == 64 else {
            return nil
        }
        let hashList = String(line[hashesRange]).split(separator: ",", omittingEmptySubsequences: false).map(String.init)
        return ParsedHeader(
            message: String(line[msgRange]),
            path: String(line[pathRange]),
            timestamp: String(line[tsRange]),
            lines: lines,
            hashes: hashList,
            signature: signature
        )
    }

    private static func sha256HexPrefix16(_ data: Data) -> String {
        let digest = SHA256.hash(data: data)
        return digest.prefix(16).map { String(format: "%02x", $0) }.joined()
    }

    public static func sha256Hex(_ data: Data) -> String {
        let digest = SHA256.hash(data: data)
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    private static func matchesFull(_ string: String, pattern: NSRegularExpression) -> Bool {
        let range = NSRange(string.startIndex..<string.endIndex, in: string)
        guard let match = pattern.firstMatch(in: string, range: range) else { return false }
        return match.range == range
    }

    public static func parseISO8601UTC(_ text: String) -> Date? {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.date(from: text)
    }
}

public extension Data {
    init?(hexString: String) {
        let chars = Array(hexString)
        guard chars.count % 2 == 0 else { return nil }
        var bytes = [UInt8]()
        bytes.reserveCapacity(chars.count / 2)
        var i = 0
        while i < chars.count {
            guard let byte = UInt8(String([chars[i], chars[i + 1]]), radix: 16) else { return nil }
            bytes.append(byte)
            i += 2
        }
        self.init(bytes)
    }
}
