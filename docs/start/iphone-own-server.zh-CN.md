---
layout: guide
lang: zh-CN
title: "为 Apple 设备搭建自己的 IKEv2 服务器"
description: "在您的 Linux 服务器上配置 strongSwan IKEv2，并安装现成的 .mobileconfig VPN 描述文件，无需额外应用。"
entrance: open
order: 14.95
---

# 为 Apple 设备搭建自己的 IKEv2 服务器

[English](iphone-own-server.md)

如果您想只在 Apple 设备自带的 **设置 → VPN** 中开启 VPN，不从 App Store 安装任何应用，只需一条命令就能在自己的 Debian 或 Ubuntu 服务器上用系统软件包配置 strongSwan IKEv2，并生成 `.mobileconfig` 描述文件。

- **所需条件：** 您自己的 Linux 服务器（带 systemd 的 Debian 或 Ubuntu）、SSH 密钥访问权限，以及在服务器商控制面板中放行 UDP 500 和 4500 端口。如需使用 Let's Encrypt 证书，还需将域名指向服务器并放行 TCP 80 端口。
- **两种证书选项：** `--cert ca` 会在您的电脑上创建私有证书颁发机构（私钥绝不会离开您的电脑），适用于纯 IP 地址或域名。`--cert letsencrypt --domain vpn.example.org` 会申请公开的 Let's Encrypt 证书并设置自动续期。
- **实际限制：** IKEv2 不伪装流量。在屏蔽 VPN 协议（UDP 500/4500）的网络中，它可能一直停留在“正在连接”或频繁断开。这时请改用带伪装的服务器：请参阅[您的 iPhone：一个适合您的方法](iphone.zh-CN.md)和 [iPhone 内置 VPN](iphone-built-in-vpn.zh-CN.md)。

## 1. 预览并安装服务器

先查看服务器主机密钥，并对照服务器商控制面板核对指纹：

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

先预览所有变更，不会修改服务器：

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

安装 strongSwan 并保存首个 `.mobileconfig` 描述文件（修改前会先请您确认）：

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

如需使用 Let's Encrypt，请添加 `--cert letsencrypt --domain vpn.example.org`。

每个描述文件默认都会让所有流量经过您的 VPN（`IncludeAllNetworks`，同时仍可访问家庭局域网设备），并按需自动连接。如需跳过家庭 Wi-Fi，请添加 `--except-wifi "Home"`；如需仅手动连接，请添加 `--no-always`。

## 2. 在 Apple 设备上安装描述文件

如需通过家庭 Wi-Fi 以二维码形式发送描述文件，请运行：

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone 和 iPad：** 用 **Safari** 打开链接（其他浏览器只会保存文件），轻点 **允许**，并在 8 分钟内打开 **设置 → 已下载描述文件 → 安装**。在 **设置 → VPN** 中开启 VPN。
- **Mac：** 打开 `.mobileconfig` 文件，然后前往 **系统设置 → 通用 → 设备管理** 进行安装。在 **系统设置 → 网络 → VPN** 中开启 VPN。
- **Apple TV：** tvOS 没有可直接下载描述文件的浏览器。请通过 Apple Configurator 或 MDM 描述文件地址安装 `.mobileconfig` 文件，然后在 **设置 → 通用 → 网络 → VPN** 中开启 VPN。

## 3. 添加或撤销设备

每台设备都会获得独立的登录名和密码，因此即使某部手机丢失，也不会影响其他设备：

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

撤销操作会更新服务器设置，并立即断开该设备的当前会话，不影响其他设备。

## 4. 检查状态或彻底移除

检查 strongSwan 是否正在运行并监听 UDP 500 和 4500 端口：

```sh
proxy-workbench unblock ikev2 status
```

移除配置、防火墙和 NAT 规则，恢复转发设置，并仅卸载此命令安装的软件包：

```sh
proxy-workbench unblock ikev2 remove
```

在每台 Apple 设备上，打开 **设置 → 通用 → VPN 与设备管理** 并轻点 **移除描述文件**。

## 如果没有成功

- **VPN 一直停留在“正在连接”。** 请检查服务器商控制面板中是否已放行 UDP 500 和 4500 端口。如果当前网络过滤 IKEv2，请按[您的 iPhone：一个适合您的方法](iphone.zh-CN.md)改用带伪装的协议。
- **Let's Encrypt 申请失败。** 请确认域名已指向服务器 IP 地址，且 TCP 80 端口未被占用并已放行。否则请改用 `--cert ca`。
- **下载的描述文件消失了。** 请用 **Safari** 下载，并在 8 分钟内打开 **设置 → 已下载描述文件** 完成安装。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
