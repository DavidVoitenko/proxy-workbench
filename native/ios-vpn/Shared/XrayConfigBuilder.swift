// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

/// Builds memory-lean Xray-core JSON and hev-socks5-tunnel YAML configs for the 50 MB iOS extension limit.
public enum XrayConfigBuilder {
    public static let localSocksPort = 10808
    public static let tunnelMTU = 1280
    /// Ports blocked through stranger servers to prevent plaintext interception (matching Android engine/guard.go).
    public static let blockedPlaintextPorts: [Int] = [21, 23, 25, 80, 110, 143, 389, 587, 1883, 5900, 8080]

    public static func buildXrayJSON(
        for server: ServerNode,
        allowPlaintextOnStrangers: Bool = false,
        browserProxy: BrowserProxy? = nil
    ) throws -> String {
        let outbound = buildOutbound(for: server)
        var rules: [[String: Any]] = []

        if server.origin.isStranger && !allowPlaintextOnStrangers {
            rules.append([
                "type": "field",
                "port": blockedPlaintextPorts.map(String.init).joined(separator: ","),
                "outboundTag": "block",
            ])
        }

        let socks: [String: Any]
        if let proxy = browserProxy {
            socks = ["auth": "password", "udp": false,
                     "accounts": [["user": proxy.username, "pass": proxy.password]]]
        } else {
            socks = ["auth": "noauth", "udp": true]
        }
        let config: [String: Any] = [
            "log": [
                "loglevel": "none",
            ],
            "inbounds": [
                [
                    "tag": "socks-in",
                    "listen": "127.0.0.1",
                    "port": browserProxy.map { Int($0.port) } ?? localSocksPort,
                    "protocol": "socks",
                    "settings": socks,
                    "sniffing": [
                        "enabled": false,
                    ],
                ],
            ],
            "outbounds": [
                outbound,
                [
                    "tag": "block",
                    "protocol": "blackhole",
                ],
            ],
            "routing": [
                "domainStrategy": "AsIs",
                "rules": rules,
            ],
        ]

        guard JSONSerialization.isValidJSONObject(config),
              let data = try? JSONSerialization.data(withJSONObject: config, options: [.sortedKeys]),
              let text = String(data: data, encoding: .utf8) else {
            throw CoreError.invalidConfig("xray_json_encoding_failed")
        }
        return text
    }

    public static func buildHevTunnelYAML(
        socksPort: Int = localSocksPort,
        mtu: Int = tunnelMTU
    ) -> String {
        // Tuned conservatively to stay well under iOS Packet Tunnel Extension's 50 MB jetsam limit.
        return """
        tunnel:
          name: tun0
          mtu: \(mtu)
          multi-queue: false
          ipv4: 198.18.0.1
          ipv6: 'fd00::1'

        socks5:
          port: \(socksPort)
          address: 127.0.0.1
          udp: 'udp'

        misc:
          task-stack-size: 20480
          tcp-buffer-size: 65536
          connect-timeout: 5000
          tcp-read-write-timeout: 60000
          udp-read-write-timeout: 30000
          udp-recv-buffer-size: 16384
          udp-copy-buffer-nums: 2
          max-session-count: 64
          log-file: stderr
          log-level: warn
          limit-nofile: 1024
        """
    }

    private static func buildOutbound(for server: ServerNode) -> [String: Any] {
        var stream = buildStreamSettings(for: server)
        if stream.isEmpty {
            stream = ["network": "tcp"]
        }
        switch server.proto {
        case .vless:
            var user: [String: Any] = [
                "id": server.options["uuid"] ?? "",
                "encryption": server.options["encryption"] ?? "none",
            ]
            if let flow = server.options["flow"], !flow.isEmpty {
                user["flow"] = flow
            }
            return [
                "tag": "proxy",
                "protocol": "vless",
                "settings": [
                    "vnext": [[
                        "address": server.host,
                        "port": server.port,
                        "users": [user],
                    ]],
                ],
                "streamSettings": stream,
            ]
        case .vmess:
            return [
                "tag": "proxy",
                "protocol": "vmess",
                "settings": [
                    "vnext": [[
                        "address": server.host,
                        "port": server.port,
                        "users": [[
                            "id": server.options["uuid"] ?? "",
                            "security": server.options["encryption"] ?? "auto",
                        ]],
                    ]],
                ],
                "streamSettings": stream,
            ]
        case .trojan:
            return [
                "tag": "proxy",
                "protocol": "trojan",
                "settings": [
                    "servers": [[
                        "address": server.host,
                        "port": server.port,
                        "password": server.options["password"] ?? "",
                    ]],
                ],
                "streamSettings": stream,
            ]
        case .shadowsocks:
            return [
                "tag": "proxy",
                "protocol": "shadowsocks",
                "settings": [
                    "servers": [[
                        "address": server.host,
                        "port": server.port,
                        "method": server.options["cipher"] ?? "aes-256-gcm",
                        "password": server.options["password"] ?? "",
                    ]],
                ],
            ]
        case .socks5:
            var entry: [String: Any] = [
                "address": server.host,
                "port": server.port,
            ]
            if let user = server.options["username"], let pass = server.options["password"] {
                entry["users"] = [["user": user, "pass": pass]]
            }
            return [
                "tag": "proxy",
                "protocol": "socks",
                "settings": ["servers": [entry]],
            ]
        case .http:
            var entry: [String: Any] = [
                "address": server.host,
                "port": server.port,
            ]
            if let user = server.options["username"], let pass = server.options["password"] {
                entry["users"] = [["user": user, "pass": pass]]
            }
            return [
                "tag": "proxy",
                "protocol": "http",
                "settings": ["servers": [entry]],
                "streamSettings": stream,
            ]
        }
    }

    private static func buildStreamSettings(for server: ServerNode) -> [String: Any] {
        let network = server.options["type"]?.lowercased() ?? "tcp"
        var stream: [String: Any] = ["network": network]
        let security = server.options["security"]?.lowercased() ?? (server.proto == .trojan ? "tls" : "none")
        if security == "reality" {
            stream["security"] = "reality"
            var reality: [String: Any] = [
                "serverName": server.options["sni"] ?? server.host,
                "fingerprint": server.options["fp"] ?? "chrome",
            ]
            if let pbk = server.options["pbk"] { reality["publicKey"] = pbk }
            if let sid = server.options["sid"] { reality["shortId"] = sid }
            if let spx = server.options["spx"] { reality["spiderX"] = spx }
            stream["realitySettings"] = reality
        } else if security == "tls" {
            stream["security"] = "tls"
            var tls: [String: Any] = [
                "serverName": server.options["sni"] ?? server.options["host"] ?? server.host,
            ]
            if let fp = server.options["fp"] { tls["fingerprint"] = fp }
            if let alpn = server.options["alpn"] {
                tls["alpn"] = alpn.split(separator: ",").map(String.init)
            }
            stream["tlsSettings"] = tls
        } else {
            stream["security"] = "none"
        }

        if network == "ws" {
            var ws: [String: Any] = ["path": server.options["path"] ?? "/"]
            if let host = server.options["host"] {
                ws["headers"] = ["Host": host]
            }
            stream["wsSettings"] = ws
        } else if network == "grpc" {
            stream["grpcSettings"] = [
                "serviceName": server.options["servicename"] ?? server.options["path"] ?? "",
            ]
        } else if network == "xhttp" || network == "splithttp" {
            var xhttp: [String: Any] = ["path": server.options["path"] ?? "/"]
            if let host = server.options["host"] { xhttp["host"] = host }
            if let mode = server.options["mode"] { xhttp["mode"] = mode }
            stream["xhttpSettings"] = xhttp
        }
        return stream
    }
}
