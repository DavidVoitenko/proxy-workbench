---
layout: guide
lang: zh-CN
title: "出行前做好准备"
description: "趁平时网络还能正常打开，提前保存应用、备用服务器和离线文件。"
entrance: open
order: 35
---

# 出行前做好准备

[English](before-a-trip.md)

您即将前往下载页面或常用服务器可能被屏蔽的地方，希望出发前先准备好应用和可用服务器。

## 一键生成出行离线包

1. 打开 **工具**，点击 **出行离线包**。
2. 选择目的地国家或地区、保存格式（**ZIP 压缩包** 或 **文件夹**）以及需要的安装包（Windows、Mac、Linux、Android）；如果您使用 iPhone，请保持勾选 **添加 iPhone 设置文件**。
3. 点击 **显示大小与内容**。在开始下载前，应用会先显示总大小、需下载大小和校验方式。这台电脑上已经校验过的安装包会直接复用，无需重复下载。
4. 点击 **生成离线包**。应用会：
   - 保存已签名的最新服务器列表（`servers/`），优先包含所选国家或地区，并生成加密的 `.pwopen` 文件（密码会单独显示，**不会**保存在离线包内）；
   - 下载所选安装包，将其与版本的 SHA-256 校验和进行比对，并检查每个文件的类型（`installers/`）；
   - 添加 iPhone 配置文件（`iphone/`：sing-box JSON 和 Clash YAML）；
   - 生成当前语言的简明说明（`README-<lang>.html` 和 `README-<lang>.txt`）以及 `SHA256SUMS.txt`。
5. 把 `.pwopen` 密码单独写在纸上，并将文件夹或 ZIP 压缩包复制到 U 盘或手机中。

命令行中也支持同样的功能（请将 `XX` 替换为两位 ISO 国家/地区代码）：

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

如果您已经有 `.pwpack` 文件（[没有网络时传递应用](without-internet.zh-CN.md)），可以加上 `--pack file.pwpack`，无需重新下载即可生成离线包。

## 手动步骤

1. 趁网络还正常，在电脑和 Android 手机上更新 Proxy Workbench。从[下载页面](https://proxyworkbench.com/download.zh-CN.html)把安装包存到 U 盘或手机，并[核对校验值](../program/download-warnings.md)。
2. 打开 **互联网 → 国家**（Android 上点按 **国家**），检查几个可能需要的国家，给可用服务器点星标，让应用优先尝试它们（[选择国家或地区](choose-country.zh-CN.md)）。
3. 在普通 Wi-Fi 下建立备用列表：在电脑上点击一次 **连接**，并通过 **明白，连接** 允许免费服务器，让应用提前保存最多 200 台服务器；在 Android 上打开 **更多 → 受限网络**，点按 **准备备用**（[只能打开获准的网站](allowed-sites-only.zh-CN.md)）。
4. 如果您有自己的服务器，请在 **我有自己的代理** 中添加，并确认能够连接（[连接自己的服务器](i-have-a-key.zh-CN.md)）。免费服务器随时可能失效，不适合用于输入密码或打开银行网站。
5. 在 **所有方式与设置 → 分享应用 → 打不开 GitHub？ → 离线分享应用 → 生成文件** 中制作离线 `.pwopen` 备份文件，并把密码单独写在纸上（[没有网络时传递应用](without-internet.zh-CN.md)）。
6. 如果想在咖啡馆和酒店 Wi-Fi 下自动开启保护，请打开 **所有方式与设置 → 选择哪些网站走连接 → 陌生网络**，并开启 **在我未标记为自己网络的网络中开启 VPN**。出发前请先了解当地规定（[在您所在的地方使用 VPN 合法吗？](is-vpn-legal.zh-CN.md)）。

## 如果还是不行

- **备用列表为空或已过期。** 出发前在电脑的普通 Wi-Fi 下允许一次免费服务器，或在 Android 上重新点按 **准备备用**。
- **到达后下载页面打不开。** 使用 U 盘或 `.pwopen` 文件安装，或者通过 Wi-Fi 从另一台设备分享应用（[没有网络时传递应用](without-internet.zh-CN.md)）。
- **目的地限制使用 VPN。** 请先了解当地法律，在需要遵守规定的地方保持关闭（[在您所在的地方使用 VPN 合法吗？](is-vpn-legal.zh-CN.md)）。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
