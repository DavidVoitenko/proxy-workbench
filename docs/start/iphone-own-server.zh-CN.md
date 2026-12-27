---
layout: guide
lang: zh-CN
title: "为 Apple 设备搭建自己的 IKEv2 服务器"
description: "为 Apple 设备搭建自己的 IKEv2 服务器 · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# 为 Apple 设备搭建自己的 IKEv2 服务器

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

对照主机管理面板核实指纹。替换地址、SSH 密钥路径和服务器公钥。查看变更计划后再确认安装。

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

在同一 Wi-Fi 网络中扫码。不要把二维码给别人看。在 VPN 设置里连接。若只希望手动连接，请在创建描述文件时加上 `--no-always`。

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

如果您的 IKEv2 服务器提供 `.mobileconfig` 文件，请用 **Safari** 打开（其他浏览器只会保存文件），点按 **允许**，并在 8 分钟内打开 **设置 → 已下载描述文件 → 安装**（[Apple](https://support.apple.com/102400)）。

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

要撤销 iPhone 的访问权限，请断开 VPN，移除描述文件，然后执行最后一条命令。

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone 内置 VPN：能做什么，不能做什么](iphone-built-in-vpn.zh-CN.md) · [能自动切换服务器的 iPhone VPN](iphone-auto-switch.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
