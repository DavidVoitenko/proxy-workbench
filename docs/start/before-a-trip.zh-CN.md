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

1. 趁网络还正常，在电脑和 Android 手机上更新 Proxy Workbench。从[下载页面](https://proxyworkbench.com/download.zh-CN.html)把安装包存到 U 盘或手机，并[核对校验值](../program/download-warnings.md)。
2. 打开 **互联网 → 国家**（Android 上点按 **国家**），检查几个可能需要的国家，给可用服务器点星标，让应用优先尝试它们（[选择国家或地区](choose-country.zh-CN.md)）。
3. 在普通 Wi-Fi 下建立备用列表：打开 **所有方式与设置 → 查找网站打不开的原因** 并点击 **准备备用**（Android 上在 **受限网络** 页面点按 **准备备用**）。应用会提前保存可用服务器（[只能打开获准的网站](allowed-sites-only.zh-CN.md)）。
4. 如果您有自己的服务器，请在 **我有自己的代理** 中添加，并确认能够连接（[连接自己的服务器](i-have-a-key.zh-CN.md)）。免费服务器随时可能失效，不适合用于输入密码或打开银行网站。
5. 在 **所有方式与设置 → 分享应用 → 打不开 GitHub？ → 离线分享应用 → 生成文件** 中制作离线 `.pwopen` 备份文件，并把密码单独写在纸上（[没有网络时传递应用](without-internet.zh-CN.md)）。
6. 如果想在咖啡馆和酒店 Wi-Fi 下自动开启保护，请打开 **所有方式与设置 → 陌生网络**，并开启 **在我未标记为自己网络的网络中开启 VPN**。出发前请先了解当地规定（[在您所在的地方使用 VPN 合法吗？](is-vpn-legal.zh-CN.md)）。

Proxy Workbench 目前还不支持一键生成某个国家的出行包，因此以上步骤需要手动把这些内容准备好。

## 如果还是不行

- **备用列表为空或已过期。** 出发前在普通 Wi-Fi 下重新点击 **准备备用**；如果打算使用免费服务器，请按提示允许一次。
- **到达后下载页面打不开。** 使用 U 盘或 `.pwopen` 文件安装，或者通过 Wi-Fi 从另一台设备分享应用（[没有网络时传递应用](without-internet.zh-CN.md)）。
- **目的地限制使用 VPN。** 请先了解当地法律，在需要遵守规定的地方保持关闭（[在您所在的地方使用 VPN 合法吗？](is-vpn-legal.zh-CN.md)）。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
