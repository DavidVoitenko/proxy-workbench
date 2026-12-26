// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import Network
#if BROWSER || os(macOS)
import WebKit
#endif

public struct BrowserProxy: Sendable, Equatable {
    let port: UInt16
    let username = UUID().uuidString
    let password = UUID().uuidString

    init(port: UInt16 = .random(in: 49152...65535)) {
        self.port = port
    }

    @available(iOS 17, macOS 14, *)
    var configuration: ProxyConfiguration {
        let endpoint = NWEndpoint.hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!)
        var proxy = ProxyConfiguration(socksv5Proxy: endpoint)
        proxy.applyCredential(username: username, password: password)
        proxy.allowFailover = false
        return proxy
    }

    #if BROWSER || os(macOS)
    @available(iOS 17, macOS 14, *)
    @MainActor
    func install(in store: WKWebsiteDataStore) -> Bool {
        store.proxyConfigurations = [configuration]
        let installed = store.proxyConfigurations
        return installed.count == 1 && !installed[0].allowFailover
    }
    #endif

    @available(iOS 17, macOS 14, *)
    func session(timeout: TimeInterval) -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = timeout
        config.timeoutIntervalForResource = timeout
        config.urlCache = nil
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.protocolClasses = [LocalDeviceRefusal.self] + (config.protocolClasses ?? [])
        config.proxyConfigurations = [configuration]
        return URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
    }
}

// Also cover requests initiated outside the address bar, including downloads.
private final class LocalDeviceRefusal: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool {
        request.url.map(BrowserAddress.localDevice) ?? true
    }

    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        client?.urlProtocol(self, didFailWithError: URLError(.unsupportedURL))
    }

    override func stopLoading() {}
}
