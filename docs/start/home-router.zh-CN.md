---
layout: guide
lang: zh-CN
title: "为自己的 VPN 服务器准备路由器文件"
description: "为六类路由器生成 WireGuard 配置文件，或为 OpenClash 生成 VLESS 配置文件。离线检查文件并保留恢复方式。"
entrance: open
order: 34.1
---

# 为自己的 VPN 服务器准备路由器文件

[English](home-router.md)

您需要[自己的服务器](own-server.zh-CN.md)，并为路由器单独准备一份客户端配置。不要同时在手机上共用同一份 WireGuard 客户端配置。请不要在路由器上使用免费公开列表。该命令只读取一个本地文件，无法验证服务器归谁所有。

## 准备文件

1. **先在电脑上保存备份。** 记录当前的 DNS、路由、设备规则和 VPN 设置。测试期间请使用网线连接路由器，并使用一个新的配置名称。
2. 在已安装 Proxy Workbench 的 Linux 或 macOS 电脑上，将您的个人配置文件保存到私密本地文件夹中，命名为 `input.conf`。文件上限为 16 KiB。请使用普通文件，不要把密钥写进命令行。
3. 从下表第一列选择一个名称。例如，针对 Keenetic 运行：

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. 导入前先打开 `router-kit/steps.txt`。程序会离线检查配置，以 `0600` 权限生成导入文件，且不会改动路由器。每次请使用一个新的文件夹。请妥善保管该文件夹和备份，不要泄露给他人。

WireGuard 需要标准客户端文件，包含一个接口、一个对端、一个 IPv4 地址以及 `AllowedIPs = 0.0.0.0/0`。如果包含 IPv6 地址，请同时提供 `::/0`。纯 IPv4 配置也可以列出 `::/0`，防止 IPv6 流量绕过隧道。脚本、搜索域、AmneziaWG 和重叠路由会被拒绝。程序会生成干净的 `home.conf` 并重新解析校验。导入前请确认您的路由器型号是否支持 IPv6、DNS 及额外字段。

VLESS 仅适用于安装了 [OpenClash](https://github.com/vernesong/OpenClash) 和兼容 Mihomo 内核的 `openwrt`。请在输入文件中保存一条带 TLS 证书校验或 Reality 的 VLESS 链接。命令会生成 `home.yaml`。在 OpenClash 中使用 **Config Manage → Upload** 上传。启用前请先检查其路由和 DNS 设置。这是 OpenWrt 上的独立组件，表格中的其他路由器在此命令下都不支持 VLESS。

## 在哪里导入 WireGuard

请参考您路由器型号的厂商指南。如果找不到对应的客户端或导入选项，请停止操作。

| 名称 | 导入与路由 |
| --- | --- |
| `openwrt` | 使用 [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) 的 [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client)。在 Network → Interfaces 中添加名为 `pwhome` 的 WireGuard VPN 接口，使用 Load configuration 导入。请检查防火墙区域、转发和 Route Allowed IPs。默认路由可能会影响整个家庭网络。 |
| `keenetic` | 支持 WireGuard 的 [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html)。在 Other connections → WireGuard 中选择 Import from a file。请检查[通过隧道访问互联网](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html)和连接优先级。 |
| `mikrotik` | 支持 `wg-import config-file` 的 [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/)。先在 Files 中上传 `home.conf`，再运行 `steps.txt` 中的导入命令。导入后删除上传的文件。请检查接口地址、路由、防火墙和源 NAT。仅导入并不会让电视走隧道。 |
| `asus-merlin` | 带 WireGuard Client 的 [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog)。在 VPN → VPN Client 中选择 WireGuard，导入文件，并在 VPN Director 中设置设备规则。 |
| `gl-inet` | [GL.iNet 固件 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/)。在 VPN → WireGuard Client 中手动添加配置并上传文件，然后在 VPN Dashboard 中选择配置和设备。 |
| `fritzbox` | 支持[导入 WireGuard 服务商配置](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/)的 FRITZ!OS。在 Internet → Permit Access → VPN (WireGuard) 中添加网络连接，为远端选择已有配置并导入文件。请检查哪些设备会使用它。 |

## 检查与撤销

启用前，请检查 DNS、IPv6，以及隧道断开时阻止流量的选项，否则路由器可能会不经过 VPN 直接发送流量。条件允许的话，先从一台设备开始测试。[检查该设备的地址](check-connection.zh-CN.md)，并确认断开 VPN 服务器后新页面无法继续加载。

撤销时，请先移除新建的设备规则，禁用并删除新配置，然后恢复原有的路由、防火墙和 DNS。在 OpenWrt 上，`ifdown pwhome` 只会停止您以此名称创建的接口。对于 OpenClash，请停止它并恢复之前的配置文件和模式。在 MikroTik 上，禁用前请先核对接口名称。恢复完整备份会一并撤销之后的改动并重启路由器。请先阅读 `steps.txt` 中的分步说明。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
