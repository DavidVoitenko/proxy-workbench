// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

// Same network configuration as browser downloads and verification requests.
@main
struct BrowserHostProbe {
    static func main() async {
        guard CommandLine.arguments.count == 3, let port = UInt16(CommandLine.arguments[1]),
              let trap = UInt16(CommandLine.arguments[2]), port > 1024, trap > 1024 else { exit(2) }
        let proxy = BrowserProxy(port: port)
        do {
            let session = proxy.session(timeout: 8)
            defer { session.invalidateAndCancel() }
            let (body, response) = try await session.data(from: URL(string: "http://probe.invalid/")!)
            guard (response as? HTTPURLResponse)?.statusCode == 200,
                  body.count < 4096, String(decoding: body, as: UTF8.self).contains("Workbench proxy test") else { exit(3) }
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
        print("blocked")
    }
}
