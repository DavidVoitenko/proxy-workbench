// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

enum RelayChecks {
    static func verifyExit(session: URLSession, expectedCountry: String?) async -> ExitVerification {
        defer { session.invalidateAndCancel() }
        do {
            let url = URL(string: "https://1.1.1.1/cdn-cgi/trace")!
            let (bytes, response) = try await session.bytes(from: url)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else { return ExitVerification(ok: false) }
            var body = Data()
            for try await byte in bytes {
                guard body.count < 4096 else { return ExitVerification(ok: false) }
                body.append(byte)
            }
            return ExitTrace.parse(body, expectedCountry: expectedCountry, throughProxy: true)
        } catch { return ExitVerification(ok: false, errorCode: "exit_unreachable") }
    }

    static func verifySiteCertificates(session: URLSession, watchedHosts: [String]) async -> CertificateCheckResult {
        var verified = [String]()
        defer { session.invalidateAndCancel() }
        for host in watchedHosts.prefix(6) {
            guard !Task.isCancelled, let url = URL(string: "https://\(host)/") else { break }
            var request = URLRequest(url: url)
            request.httpMethod = "HEAD"
            do {
                let (_, response) = try await session.bytes(for: request)
                if response.url?.host == host, response is HTTPURLResponse { verified.append(host) }
            } catch let err as URLError {
                if [.serverCertificateUntrusted, .serverCertificateHasBadDate, .serverCertificateHasUnknownRoot,
                    .serverCertificateNotYetValid, .secureConnectionFailed].contains(err.code) {
                    return CertificateCheckResult(verdict: .forged, verifiedSites: verified, forgedHost: host)
                }
            } catch { continue }
        }
        return CertificateCheckResult(verdict: verified.isEmpty ? .silent : .genuine, verifiedSites: verified)
    }
}

#if (USE_REAL_CORE || (BROWSER && !targetEnvironment(simulator))) && canImport(LibXray)
import LibXray

func invokeLibXray(method: String, payload: [String: Any]) -> [String: Any] {
    let envelope: [String: Any] = [
        "apiVersion": 3,
        "method": method,
        "payload": payload,
    ]
    guard let reqData = try? JSONSerialization.data(withJSONObject: envelope),
          let reqText = String(data: reqData, encoding: .utf8) else {
        return ["success": false, "error": "request_encode_failed"]
    }
    let rawReply = LibXrayInvoke(reqText)
    guard let replyData = rawReply.data(using: .utf8),
          let json = try? JSONSerialization.jsonObject(with: replyData) as? [String: Any] else {
        return ["success": false, "error": "reply_decode_failed"]
    }
    return json
}
#endif
