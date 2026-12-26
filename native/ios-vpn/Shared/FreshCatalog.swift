// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

public struct FreshCatalogSummary: Equatable, Sendable {
    public let schema: Int
    public let checkedAt: Date?
    public let asked: Int
    public let opened: Int
    public let answered: Int
    public let published: Int
    public let countries: [CountrySummary]

    public init(
        schema: Int,
        checkedAt: Date?,
        asked: Int,
        opened: Int,
        answered: Int,
        published: Int,
        countries: [CountrySummary]
    ) {
        self.schema = schema
        self.checkedAt = checkedAt
        self.asked = asked
        self.opened = opened
        self.answered = answered
        self.published = published
        self.countries = countries
    }
}

public enum FreshCatalogError: Error, Equatable, Sendable {
    case consentRequired
    case insecureURL
    case payloadTooLarge
    case invalidJSON
    case unsupportedSchema(Int)
    case signatureFailed
    case staleList
    case invalidCountryCode
    case unavailable
}

public protocol HTTPFetching: Sendable {
    func fetch(url: URL, maxBytes: Int, timeout: TimeInterval) async throws -> Data
}

final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

public struct URLSessionHTTPFetcher: HTTPFetching {
    public init() {}

    public func fetch(url: URL, maxBytes: Int, timeout: TimeInterval) async throws -> Data {
        guard url.scheme?.lowercased() == "https", url.host != nil, url.user == nil,
              url.password == nil, url.absoluteString.utf8.count <= 8192 else {
            throw FreshCatalogError.insecureURL
        }
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForResource = timeout
        config.timeoutIntervalForRequest = timeout
        config.urlCache = nil
        config.httpCookieStorage = nil
        let session = URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        var request = URLRequest(url: url)
        request.setValue("WorkbenchVPN-iOS/1.0", forHTTPHeaderField: "User-Agent")
        let (bytes, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse, (200...299).contains(http.statusCode) else {
            throw FreshCatalogError.unavailable
        }
        guard response.expectedContentLength <= maxBytes else { throw FreshCatalogError.payloadTooLarge }
        var data = Data()
        for try await byte in bytes {
            guard data.count < maxBytes else { throw FreshCatalogError.payloadTooLarge }
            data.append(byte)
        }
        return data
    }
}

public struct FreshCatalogClient: Sendable {
    public static let maxJSONBytes = 1 * 1024 * 1024
    public static let maxListBytes = 4 * 1024 * 1024

    public static let freshJSONURLs: [String] = [
        "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.json",
        "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.json",
        "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.json",
        "https://fastly.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.json",
        "https://gcore.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.json",
    ]

    public static let freshListURLs: [String] = [
        "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt",
        "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt",
        "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt",
        "https://fastly.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt",
        "https://gcore.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt",
        "https://cdn.statically.io/gh/DavidVoitenko/proxy-workbench/servers/fresh.txt",
    ]

    public static let manifestURLs: [(manifest: String, sig: String)] = [
        (
            "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/manifest.txt",
            "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/manifest.sig"
        ),
        (
            "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/manifest.txt",
            "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/manifest.sig"
        ),
    ]

    public static func countryListURLs(for code: String) -> [String]? {
        let upper = code.uppercased()
        guard upper.count == 2, upper.allSatisfy({ $0.isASCII && $0.isLetter && $0.isUppercase }) else {
            return nil
        }
        return [
            "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/\(upper).txt",
            "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/servers/\(upper).txt",
            "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/\(upper).txt",
            "https://fastly.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/\(upper).txt",
        ]
    }

    private let fetcher: any HTTPFetching
    private let keys: [String]
    private let now: @Sendable () -> Date

    public init(
        fetcher: any HTTPFetching = URLSessionHTTPFetcher(),
        keys: [String] = SignedListVerifier.defaultKeys,
        now: @escaping @Sendable () -> Date = { Date() }
    ) {
        self.fetcher = fetcher
        self.keys = keys
        self.now = now
    }

    public static func parseFreshJSON(_ data: Data) throws -> FreshCatalogSummary {
        guard data.count <= maxJSONBytes else {
            throw FreshCatalogError.payloadTooLarge
        }
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw FreshCatalogError.invalidJSON
        }
        guard let number = object["schema"] as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID() else {
            throw FreshCatalogError.invalidJSON
        }
        let schema = object["schema"] as? Int ?? 0
        guard schema == 1 else {
            throw FreshCatalogError.unsupportedSchema(schema)
        }
        let checkedAt = (object["checked_at"] as? String).flatMap(SignedListVerifier.parseISO8601UTC)
        let asked = object["asked"] as? Int ?? 0
        let opened = object["opened"] as? Int ?? 0
        let answered = object["answered"] as? Int ?? 0
        let published = object["published"] as? Int ?? 0
        let rawCountries = object["countries"] as? [String: Int] ?? [:]
        let medianMs = object["median_ms"] as? [String: Int] ?? [:]
        let medianKbps = object["median_kbps"] as? [String: Int] ?? [:]
        let medianLife = object["median_life_h"] as? [String: Int] ?? [:]

        var summaries: [CountrySummary] = []
        for (rawCode, count) in rawCountries {
            let code = rawCode.uppercased()
            guard code.count == 2, code.allSatisfy({ $0.isASCII && $0.isLetter }) else { continue }
            guard (1...1_000_000).contains(count) else { continue }
            summaries.append(CountrySummary(
                code: code,
                workingCount: 0,
                listedCount: count,
                medianMs: medianMs[rawCode] ?? medianMs[code] ?? 0,
                medianKbps: medianKbps[rawCode] ?? medianKbps[code],
                medianLifeHours: medianLife[rawCode] ?? medianLife[code]
            ))
        }
        summaries.sort { lhs, rhs in
            let lms = lhs.medianMs > 0 ? lhs.medianMs : Int.max
            let rms = rhs.medianMs > 0 ? rhs.medianMs : Int.max
            if lms != rms { return lms < rms }
            return lhs.code < rhs.code
        }
        return FreshCatalogSummary(
            schema: schema,
            checkedAt: checkedAt,
            asked: asked,
            opened: opened,
            answered: answered,
            published: published,
            countries: summaries
        )
    }

    /// Loads `fresh.json` after verifying consent, HTTPS, and mirror manifest signature when not fetched directly from GitHub.
    public func loadSummary(consent: Bool, jsonURLs: [String] = FreshCatalogClient.freshJSONURLs, timeout: TimeInterval = 12) async throws -> FreshCatalogSummary {
        guard consent else { throw FreshCatalogError.consentRequired }
        var lastError: FreshCatalogError = .unavailable
        for rawURL in jsonURLs {
            try Task.checkCancellation()
            guard let url = URL(string: rawURL), url.scheme?.lowercased() == "https" else {
                lastError = .insecureURL
                continue
            }
            do {
                let data = try await fetcher.fetch(url: url, maxBytes: Self.maxJSONBytes, timeout: timeout)
                if !rawURL.hasPrefix("https://raw.githubusercontent.com/") {
                    let verified = await verifyAgainstManifest(filePath: "fresh.json", fileData: data, timeout: timeout)
                    if !verified {
                        lastError = .signatureFailed
                        continue
                    }
                }
                return try Self.parseFreshJSON(data)
            } catch let err as FreshCatalogError {
                lastError = err
            } catch {
                lastError = .unavailable
            }
        }
        throw lastError
    }

    /// Loads `fresh.txt` or `servers/XX.txt` and enforces SignedListVerifier on every mirror URL.
    public func loadServerList(
        consent: Bool,
        urls: [String] = FreshCatalogClient.freshListURLs,
        timeout: TimeInterval = 15
    ) async throws -> [ServerNode] {
        guard consent else { throw FreshCatalogError.consentRequired }
        var partialBest: Data?
        var lastError: FreshCatalogError = .unavailable

        for rawURL in urls {
            try Task.checkCancellation()
            guard let url = URL(string: rawURL), url.scheme?.lowercased() == "https" else {
                lastError = .insecureURL
                continue
            }
            do {
                let raw = try await fetcher.fetch(url: url, maxBytes: Self.maxListBytes, timeout: timeout)
                let bodyData: Data
                if let signedPath = SignedListVerifier.signedPath(for: rawURL) {
                    guard let sure = SignedListVerifier.proved(path: signedPath, raw: raw, keys: keys) else {
                        lastError = .signatureFailed
                        continue
                    }
                    if !SignedListVerifier.signedWhole(raw: raw, sure: sure, now: now()) {
                        if partialBest == nil || sure.count > (partialBest?.count ?? 0) {
                            partialBest = sure
                        }
                        lastError = .staleList
                        continue
                    }
                    bodyData = sure
                } else if rawURL.hasPrefix("https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/") {
                    bodyData = raw
                } else {
                    lastError = .signatureFailed
                    continue
                }
                guard let text = String(data: bodyData, encoding: .utf8) else {
                    lastError = .invalidJSON
                    continue
                }
                let parsed = ShareLinkParser.parse(text, origin: .publicList)
                if !parsed.servers.isEmpty {
                    return parsed.servers
                }
                lastError = .unavailable
            } catch let err as FreshCatalogError {
                lastError = err
            } catch {
                lastError = .unavailable
            }
        }

        if let fallback = partialBest, let text = String(data: fallback, encoding: .utf8) {
            let parsed = ShareLinkParser.parse(text, origin: .publicList)
            if !parsed.servers.isEmpty {
                return parsed.servers
            }
        }
        throw lastError
    }

    /// Downloads an HTTPS subscription list and parses its servers with `.subscription` origin.
    public func loadSubscription(url rawURL: String, timeout: TimeInterval = 15) async throws -> [ServerNode] {
        guard rawURL.utf8.count <= 8192, let url = URL(string: rawURL), url.scheme?.lowercased() == "https",
              url.host != nil, url.user == nil, url.password == nil else {
            throw FreshCatalogError.insecureURL
        }
        let data = try await fetcher.fetch(url: url, maxBytes: ShareLinkParser.maxInputBytes, timeout: timeout)
        guard let text = String(data: data, encoding: .utf8) else {
            throw FreshCatalogError.invalidJSON
        }
        let parsed = ShareLinkParser.parse(text, origin: .subscription)
        guard !parsed.servers.isEmpty else {
            throw FreshCatalogError.unavailable
        }
        return parsed.servers
    }

    private func verifyAgainstManifest(filePath: String, fileData: Data, timeout: TimeInterval) async -> Bool {
        for pair in Self.manifestURLs {
            if Task.isCancelled { return false }
            guard let mURL = URL(string: pair.manifest), let sURL = URL(string: pair.sig) else { continue }
            do {
                let mData = try await fetcher.fetch(url: mURL, maxBytes: 256 * 1024, timeout: timeout)
                let sData = try await fetcher.fetch(url: sURL, maxBytes: 4 * 1024, timeout: timeout)
                if SignedListVerifier.verifyManifest(
                    manifestData: mData,
                    signatureData: sData,
                    filePath: filePath,
                    fileData: fileData,
                    keys: keys,
                    now: now()
                ) {
                    return true
                }
            } catch {
                continue
            }
        }
        return false
    }
}
