// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

// Same network configuration as browser downloads and verification requests.
@main
struct BrowserHostProbe {
    static func main() async {
        guard CommandLine.arguments.count == 3, let port = UInt16(CommandLine.arguments[1]),
              let trap = UInt16(CommandLine.arguments[2]), port > 1024, trap > 1024 else { exit(2) }
        let fixture = BrowserProxy(port: port)
        #if BROWSER
        for proto in ServerProtocol.allCases {
            let server = ServerNode(proto: proto, title: "Test", host: "127.0.0.1", port: Int(port),
                                    options: ["uuid": UUID().uuidString, "password": fixture.password,
                                              "username": fixture.username])
            guard let json = try? XrayConfigBuilder.buildXrayJSON(for: server, browserProxy: BrowserProxy()),
                  invokeLibXray(method: "testXray", payload: ["xrayJson": json])["success"] as? Bool == true else {
                print("libXray rejected \(proto.rawValue) config")
                exit(11)
            }
        }
        let core = BrowserCore()
        let node = ServerNode(proto: .socks5, title: "Test", host: "127.0.0.1", port: Int(port),
                              options: ["username": fixture.username, "password": fixture.password])
        do {
            try await core.start(config: TunnelStartConfig(server: node, xrayJSON: "", hevYAML: ""))
            try await core.enableForwarding()
        } catch {
            await core.stop()
            print("libXray failed to start or report running: \(error)")
            exit(8)
        }
        guard let proxy = await core.verified else { exit(9) }
        #else
        let proxy = fixture
        #endif
        do {
            let session = proxy.session(timeout: 8)
            defer { session.invalidateAndCancel() }
            let (body, response) = try await session.data(from: URL(string: "http://probe.invalid/")!)
            guard (response as? HTTPURLResponse)?.statusCode == 200,
                  body.count < 4096, String(decoding: body, as: UTF8.self).contains("Workbench proxy test") else { exit(3) }
            let folder = URL.currentDirectory().appendingPathComponent("file")
            let file = try await BrowserDownload.fetch(URL(string: "http://probe.invalid/file")!, proxy: proxy, folder: folder)
            guard try Data(contentsOf: file) == body else { exit(12) }
            let large = URL.currentDirectory().appendingPathComponent("too-large")
            do {
                _ = try await BrowserDownload.fetch(URL(string: "http://probe.invalid/too-large")!, proxy: proxy, folder: large)
                exit(13)
            } catch let error as URLError {
                guard error.code == .badServerResponse, !FileManager.default.fileExists(atPath: large.path) else {
                    print("Oversized download: \(error.code.rawValue)")
                    exit(14)
                }
            }
        } catch {
            print("Local SOCKS probe failed: \((error as NSError).code)")
            exit(4)
        }
        print("loaded")
        fflush(stdout)
        guard readLine() == "stopped" else { exit(5) }
        for target in ["http://probe.invalid/second", "http://127.0.0.1:\(trap)/direct"] {
            do {
                let session = proxy.session(timeout: 8)
                defer { session.invalidateAndCancel() }
                _ = try await session.data(from: URL(string: target)!)
                exit(6)
            } catch {
                if target.contains("127.0.0.1"), (error as NSError).code != NSURLErrorUnsupportedURL { exit(7) }
            }
        }
        #if BROWSER
        await core.stop()
        guard await core.verified == nil, !(await core.isRunning()) else { exit(10) }
        #endif
        print("blocked")
    }
}
