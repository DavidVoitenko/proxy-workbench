// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

public struct ParsedImport: Equatable, Sendable {
    public let servers: [ServerNode]
    public let subscriptionURLs: [String]
    public let rejectedCount: Int

    public init(servers: [ServerNode], subscriptionURLs: [String], rejectedCount: Int) {
        self.servers = servers
        self.subscriptionURLs = subscriptionURLs
        self.rejectedCount = rejectedCount
    }
}

/// Parses share links, proxy lines, base64 subscription bodies, and HTTPS subscription addresses.
public enum ShareLinkParser {
    public static let maxInputBytes = 2 * 1024 * 1024
    public static let maxServers = 512
    public static let maxSubscriptions = 32
    public static let maxLinkBytes = 8192

    private static let linkSchemes = ["vless://", "vmess://", "trojan://", "ss://", "socks5://", "socks://", "http://", "https://"]
    private static let delayRegex = try! NSRegularExpression(pattern: #"\b(\d{1,5})\s*ms\b"#, options: .caseInsensitive)

    public static func parse(_ rawInput: String, origin: ServerOrigin = .own) -> ParsedImport {
        guard rawInput.utf8.count <= (origin == .publicList ? FreshCatalogClient.maxListBytes : maxInputBytes) else {
            return ParsedImport(servers: [], subscriptionURLs: [], rejectedCount: 1)
        }
        let cleaned = rawInput.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n")
        let trimmed = cleaned.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return ParsedImport(servers: [], subscriptionURLs: [], rejectedCount: 0)
        }

        // Attempt base64 decode when input looks like a single opaque subscription payload.
        let workingText: String
        if !trimmed.contains("://") && !trimmed.contains("\n"), let decoded = decodeBase64Flexible(trimmed), decoded.contains("://") {
            workingText = decoded
        } else {
            workingText = trimmed
        }

        var servers: [ServerNode] = []
        var seenIDs: Set<String> = []
        var subscriptions: [String] = []
        var rejected = 0

        for rawLine in workingText.split(omittingEmptySubsequences: true, whereSeparator: { $0.isNewline }) {
            if rawLine.utf8.count > maxLinkBytes { rejected += 1; continue }
            if servers.count >= maxServers { break }
            let line = rawLine.trimmingCharacters(in: .whitespacesAndNewlines)
            if line.isEmpty || line.hasPrefix("#") || line.contains(where: { $0.asciiValue.map({ $0 < 32 && $0 != 9 }) ?? false }) {
                continue
            }

            // Extract embedded links from mixed chat messages or parse whole line.
            let tokens = extractCandidates(from: line)
            if tokens.isEmpty {
                if let proxyNode = parseHostPortLine(line, origin: origin) {
                    if seenIDs.insert(proxyNode.id).inserted {
                        servers.append(proxyNode)
                    }
                } else {
                    rejected += 1
                }
                continue
            }

            for token in tokens {
                if servers.count >= maxServers { break }
                let lower = token.lowercased()
                if lower.hasPrefix("https://") {
                    if let url = URL(string: token), url.host != nil, url.user == nil {
                        if subscriptions.count < maxSubscriptions, !subscriptions.contains(token) {
                            subscriptions.append(token)
                        }
                    } else if let httpNode = parseProxyURL(token, proto: .http, origin: origin) {
                        if seenIDs.insert(httpNode.id).inserted { servers.append(httpNode) }
                    } else {
                        rejected += 1
                    }
                    continue
                }
                if lower.hasPrefix("http://") {
                    // Reject insecure HTTP subscription links; accept only explicit HTTP proxy links with port or credentials.
                    if let httpNode = parseProxyURL(token, proto: .http, origin: origin), httpNode.options["password"] != nil || URL(string: token)?.port != nil {
                        if seenIDs.insert(httpNode.id).inserted { servers.append(httpNode) }
                    } else {
                        rejected += 1
                    }
                    continue
                }
                if let node = parseShareLink(token, origin: origin) {
                    if seenIDs.insert(node.id).inserted {
                        servers.append(node)
                    }
                } else {
                    rejected += 1
                }
            }
        }

        return ParsedImport(servers: servers, subscriptionURLs: subscriptions, rejectedCount: rejected)
    }

    public static func parseShareLink(_ link: String, origin: ServerOrigin = .own) -> ServerNode? {
        guard link.utf8.count <= maxLinkBytes else { return nil }
        let lower = link.lowercased()
        if lower.hasPrefix("vless://") { return parseVLESS(link, origin: origin) }
        if lower.hasPrefix("vmess://") { return parseVMess(link, origin: origin) }
        if lower.hasPrefix("trojan://") { return parseTrojan(link, origin: origin) }
        if lower.hasPrefix("ss://") { return parseShadowsocks(link, origin: origin) }
        if lower.hasPrefix("socks5://") || lower.hasPrefix("socks://") { return parseProxyURL(link, proto: .socks5, origin: origin) }
        if lower.hasPrefix("http://") || lower.hasPrefix("https://") { return parseProxyURL(link, proto: .http, origin: origin) }
        return nil
    }

    private static func extractCandidates(from line: String) -> [String] {
        var found: [String] = []
        let parts = line.components(separatedBy: .whitespaces)
        for part in parts where !part.isEmpty {
            let trimmed = part.trimmingCharacters(in: CharacterSet(charactersIn: "<>\"',;()[]"))
            let lower = trimmed.lowercased()
            if linkSchemes.contains(where: { lower.hasPrefix($0) }) {
                found.append(trimmed)
            }
        }
        return found
    }

    private static func parseVLESS(_ link: String, origin: ServerOrigin) -> ServerNode? {
        guard let comps = URLComponents(string: link),
              let host = comps.host, !host.isEmpty,
              let port = comps.port, (1...65535).contains(port),
              let uuid = comps.user, !uuid.isEmpty else {
            return nil
        }
        var opts: [String: String] = ["uuid": uuid]
        for item in comps.queryItems ?? [] {
            if let value = item.value, !value.isEmpty {
                opts[item.name.lowercased()] = value
            }
        }
        let remark = decodeRemark(comps.fragment) ?? host
        return ServerNode(
            proto: .vless,
            title: remark,
            host: host,
            port: port,
            countryCode: extractCountryCode(from: remark),
            delayMs: extractDelayMs(from: remark),
            origin: origin,
            rawLink: link,
            options: opts
        )
    }

    private static func parseTrojan(_ link: String, origin: ServerOrigin) -> ServerNode? {
        guard let comps = URLComponents(string: link),
              let host = comps.host, !host.isEmpty,
              let port = comps.port, (1...65535).contains(port),
              let password = comps.user, !password.isEmpty else {
            return nil
        }
        var opts: [String: String] = ["password": password]
        for item in comps.queryItems ?? [] {
            if let value = item.value, !value.isEmpty {
                opts[item.name.lowercased()] = value
            }
        }
        let remark = decodeRemark(comps.fragment) ?? host
        return ServerNode(
            proto: .trojan,
            title: remark,
            host: host,
            port: port,
            countryCode: extractCountryCode(from: remark),
            delayMs: extractDelayMs(from: remark),
            origin: origin,
            rawLink: link,
            options: opts
        )
    }

    private static func parseVMess(_ link: String, origin: ServerOrigin) -> ServerNode? {
        let payload = String(link.dropFirst("vmess://".count))
        guard let decoded = decodeBase64Flexible(payload),
              let data = decoded.data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let host = json["add"] as? String, !host.isEmpty,
              let uuid = json["id"] as? String, !uuid.isEmpty else {
            return nil
        }
        let port: Int
        if let pInt = json["port"] as? Int { port = pInt }
        else if let pStr = json["port"] as? String, let parsed = Int(pStr) { port = parsed }
        else { return nil }
        guard (1...65535).contains(port) else { return nil }

        var opts: [String: String] = ["uuid": uuid]
        if let net = json["net"] as? String, !net.isEmpty { opts["type"] = net.lowercased() }
        if let tls = json["tls"] as? String, !tls.isEmpty { opts["security"] = tls.lowercased() }
        if let sni = json["sni"] as? String, !sni.isEmpty { opts["sni"] = sni }
        if let path = json["path"] as? String, !path.isEmpty { opts["path"] = path }
        if let hostHeader = json["host"] as? String, !hostHeader.isEmpty { opts["host"] = hostHeader }
        if let scy = json["scy"] as? String, !scy.isEmpty { opts["encryption"] = scy }
        let remark = (json["ps"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? host

        return ServerNode(
            proto: .vmess,
            title: remark,
            host: host,
            port: port,
            countryCode: extractCountryCode(from: remark),
            delayMs: extractDelayMs(from: remark),
            origin: origin,
            rawLink: link,
            options: opts
        )
    }

    private static func parseShadowsocks(_ link: String, origin: ServerOrigin) -> ServerNode? {
        let withoutScheme = String(link.dropFirst("ss://".count))
        let fragmentSplit = withoutScheme.split(separator: "#", maxSplits: 1, omittingEmptySubsequences: false)
        let mainPart = String(fragmentSplit[0])
        let remark = fragmentSplit.count > 1 ? (decodeRemark(String(fragmentSplit[1])) ?? "") : ""

        let userInfo: String
        let hostPortPart: String
        if let atIndex = mainPart.lastIndex(of: "@") {
            let rawCred = String(mainPart[..<atIndex])
            hostPortPart = String(mainPart[mainPart.index(after: atIndex)...]).split(separator: "?", maxSplits: 1).first.map(String.init) ?? ""
            if rawCred.contains(":") {
                userInfo = rawCred.removingPercentEncoding ?? rawCred
            } else if let decoded = decodeBase64Flexible(rawCred), decoded.contains(":") {
                userInfo = decoded
            } else {
                return nil
            }
        } else {
            let cleaned = mainPart.split(separator: "?", maxSplits: 1).first.map(String.init) ?? mainPart
            guard let decoded = decodeBase64Flexible(cleaned), let at = decoded.lastIndex(of: "@") else {
                return nil
            }
            userInfo = String(decoded[..<at])
            hostPortPart = String(decoded[decoded.index(after: at)...])
        }

        let credParts = userInfo.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: false)
        guard credParts.count == 2, !credParts[0].isEmpty, !credParts[1].isEmpty,
              let (host, port) = splitHostPort(hostPortPart) else {
            return nil
        }
        let title = remark.isEmpty ? host : remark
        return ServerNode(
            proto: .shadowsocks,
            title: title,
            host: host,
            port: port,
            countryCode: extractCountryCode(from: title),
            delayMs: extractDelayMs(from: title),
            origin: origin,
            rawLink: link,
            options: ["cipher": String(credParts[0]), "password": String(credParts[1])]
        )
    }

    private static func parseProxyURL(_ link: String, proto: ServerProtocol, origin: ServerOrigin) -> ServerNode? {
        guard let comps = URLComponents(string: link),
              let host = comps.host, !host.isEmpty else {
            return nil
        }
        let defaultPort = comps.scheme?.lowercased() == "https" ? 443 : 1080
        let port = comps.port ?? defaultPort
        guard (1...65535).contains(port) else { return nil }
        var opts: [String: String] = [:]
        if comps.scheme?.lowercased() == "https" { opts["security"] = "tls" }
        if let user = comps.user, !user.isEmpty { opts["username"] = user }
        if let pass = comps.password, !pass.isEmpty { opts["password"] = pass }
        let remark = decodeRemark(comps.fragment) ?? host
        return ServerNode(
            proto: proto,
            title: remark,
            host: host,
            port: port,
            countryCode: extractCountryCode(from: remark),
            delayMs: extractDelayMs(from: remark),
            origin: origin,
            rawLink: link,
            options: opts
        )
    }

    private static func parseHostPortLine(_ line: String, origin: ServerOrigin) -> ServerNode? {
        let parts = line.split(separator: ":", omittingEmptySubsequences: false).map(String.init)
        guard parts.count == 2 || parts.count == 4,
              !parts[0].isEmpty,
              !parts[0].contains(" "),
              let port = Int(parts[1]), (1...65535).contains(port) else {
            return nil
        }
        var opts: [String: String] = [:]
        if parts.count == 4 {
            opts["username"] = parts[2]
            opts["password"] = parts[3]
        }
        return ServerNode(
            proto: .http,
            title: "\(parts[0]):\(port)",
            host: parts[0],
            port: port,
            origin: origin,
            rawLink: line,
            options: opts
        )
    }

    private static func splitHostPort(_ value: String) -> (String, Int)? {
        let trimmed = value.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard let colon = trimmed.lastIndex(of: ":") else { return nil }
        var host = String(trimmed[..<colon])
        if host.hasPrefix("[") && host.hasSuffix("]") {
            host = String(host.dropFirst().dropLast())
        }
        guard !host.isEmpty, let port = Int(trimmed[trimmed.index(after: colon)...]), (1...65535).contains(port) else {
            return nil
        }
        return (host, port)
    }

    private static func decodeRemark(_ fragment: String?) -> String? {
        guard let fragment, !fragment.isEmpty else { return nil }
        return fragment.removingPercentEncoding ?? fragment
    }

    public static func decodeBase64Flexible(_ raw: String) -> String? {
        var s = raw
            .replacingOccurrences(of: "-", with: "+")
            .replacingOccurrences(of: "_", with: "/")
            .components(separatedBy: .whitespacesAndNewlines)
            .joined()
        let rem = s.count % 4
        if rem > 0 {
            s += String(repeating: "=", count: 4 - rem)
        }
        guard let data = Data(base64Encoded: s) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public static func extractCountryCode(from text: String) -> String? {
        let scalars = Array(text.unicodeScalars)
        // Look for Unicode Regional Indicator pair (flag emoji).
        if scalars.count >= 2 {
            for i in 0..<(scalars.count - 1) {
                let a = scalars[i].value
                let b = scalars[i + 1].value
                if (0x1F1E6...0x1F1FF).contains(a) && (0x1F1E6...0x1F1FF).contains(b) {
                    let first = UnicodeScalar(a - 0x1F1E6 + 0x41)!
                    let second = UnicodeScalar(b - 0x1F1E6 + 0x41)!
                    return String([Character(first), Character(second)])
                }
            }
        }
        return nil
    }

    public static func extractDelayMs(from text: String) -> Int? {
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        guard let match = delayRegex.firstMatch(in: text, range: range),
              let numRange = Range(match.range(at: 1), in: text),
              let value = Int(text[numRange]), value > 0 else {
            return nil
        }
        return value
    }
}
