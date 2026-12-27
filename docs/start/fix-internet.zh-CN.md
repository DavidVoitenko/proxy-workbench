---
layout: guide
lang: zh-CN
title: "使用 VPN 后修复网络"
description: "在 Windows、macOS 或 Linux 上查找关闭或移除 VPN 后残留的设置，按需恢复网络，并查询 Windows VPN 错误代码。"
entrance: both
order: 6.5
---

# 使用 VPN 后修复网络

[English](fix-internet.md)

您关闭或移除了 VPN，但网站打不开了。可能是其他程序留下了代理或 DNS 地址。如需先关闭或删除 VPN 应用，请查看[如何关闭或移除任意 VPN](turn-off-vpn.zh-CN.md)。

**需要的卡片：使用 VPN 后修复网络**

## 1. 仅检查，不做更改

打开 **使用 VPN 后修复网络** 卡片并点击 **检查**。此检查只在您的电脑上进行，不会修改任何内容，也不会打开任何网站。

它会检查以下项目：
- Windows、macOS 和 Linux 上的系统代理和自动代理选择（PAC 或 WPAD）。
- DNS 地址，包括在没有 DNS 服务运行的情况下指向 `127.0.0.1` 或不可用地址的设置。
- VPN 应用留下的默认路由和网络适配器。
- 常见 VPN 和代理工具的后台服务。
- 代理环境变量（`HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY`、`FTP_PROXY`、`NO_PROXY`）。
- Windows 服务代理（WinHTTP）和 Windows DNS 规则（NRPT）。
- 可能会重新开启代理的开机启动应用和计划任务。

每行旁边显示的应用名称只是线索，真正的原因可能不同。

## 2. 确认后修复与撤销

检查完成后，应用会列出可以安全执行的操作清单。默认不会自动勾选任何项目。

1. 查看列表，只勾选您想执行的步骤。
2. 点击 **应用所选项目**。每执行一步前，应用都会把原来的值保存到 `~/.proxy-workbench/repair/undo.json`。
3. 如需恢复原来的设置，请点击 **检查**，勾选已保存的步骤，然后点击 **撤销**。

重新检查不会破坏已保存的备份。如果在备份后有其他工具改动了某项设置，应用会保持该设置和备份不变。

**公司或受管理的电脑。** 如果存在组策略、MDM 描述文件或 NRPT 规则，该卡片会切换为仅检查模式。请联系您的管理员。

**Proxy Workbench 自身。** 如果应用自己的连接、保护或恢复功能正在运行，该卡片只会进行检查，以免干扰自身的恢复流程。如需彻底移除 Proxy Workbench 的所有设置，请查看[卸载应用](remove-the-app.zh-CN.md)。

## 3. 代理会自动重新开启

有些程序会在登录时或按定时器重新开启系统代理。检查会标出以下项目：
- **Windows：** 名称或命令中提到 VPN 或代理写入操作（`ProxyEnable`、`ProxyServer`、`AutoConfigURL`、`winhttp set proxy`、`Set-ItemProperty` 或 `reg add`）的启动项和已启用计划任务。
- **macOS：** `~/Library/LaunchAgents` 中已启用的 plist 文件。
- **Linux：** `~/.config/autostart` 中已启用的 `.desktop` 文件。

标明会写入代理的行，表示该命令似乎会更改代理设置。请打开“启动”、“任务计划程序”、“登录项”或桌面自启动设置，找到该名称，并在对应程序内关闭自动代理设置。

## 4. WSL 2 和 Docker

这两项设置会单独列出，只有您勾选后才会应用。

- **WSL 2（Windows 11 内部版本 22621 或更高版本）：** 在 `~/.wslconfig` 的 `[wsl2]` 下添加 `dnsTunneling=true` 和 `autoProxy=true`，同时保留原有注释、换行符和其他段落不变。应用或撤销后，请保存工作并重启 WSL。
- **Docker：** 创建 `~/.proxy-workbench/repair/docker-proxy.list`，供 `docker run --env-file` 使用，指向 `http://host.docker.internal:<port>`。应用不会读取 Docker 凭据。在 Linux Engine 上，请加上 `--add-host=host.docker.internal:host-gateway`。如果您设置了 `DOCKER_HOST`、`DOCKER_CONTEXT` 或 `DOCKER_CONFIG`，请直接在 Docker 中查看这些设置。

## 5. Windows VPN 错误代码

在修复卡片的 **Windows VPN 错误代码** 输入框中输入代码，或在离线状态下运行以下命令：

```sh
proxy-workbench diagnose vpn-error 809
```

支持的代码：

- **628：** 服务器中断了连接。打开 **设置 → 网络和 Internet → VPN**。选择该连接，向服务提供商核对地址和 VPN 类型，然后重试。
- **691：** 登录被拒绝。在 VPN 中选择该连接 → **高级选项** → **清除登录信息**。重新输入您的信息。如果问题依旧，请联系管理员核对访问权限。
- **720：** 无法协商网络协议。按 Win+R，输入 `ncpa.cpl`，打开 VPN 属性 → **网络**。检查是否已启用服务提供商所需的 IPv4 或 IPv6 协议。
- **789：** L2TP/IPsec 安全检查未通过。打开 VPN 属性 → **安全** → **高级设置**。与管理员核对验证方式、证书或预共享密钥。
- **806：** 已联系上服务器，但隧道未能建立。如果使用 PPTP，请管理员检查 GRE（协议 47）。如果服务提供商支持，请在 VPN 设置中换用其他类型。
- **809：** VPN 服务器未及时响应。打开 VPN → **高级选项** → **编辑**，核对服务器地址。如果使用 IPsec，请管理员检查 UDP 端口 500 和 4500。
- **868：** DNS 找不到服务器地址。打开 VPN → **高级选项** → **编辑**，核对服务器名称。如果名称正确，请在修复卡片中点击 **检查** 并排查 DNS。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
