---
layout: guide
lang: zh-CN
title: "适用于 Chrome、Edge 和 Firefox 的免费 VPN 扩展"
description: "无需安装桌面软件或管理员权限，即可在 Chrome、Edge、Brave、Opera 或 Firefox 中加载开源浏览器扩展。"
entrance: open
order: 66
---

# 适用于 Chrome、Edge 和 Firefox 的免费 VPN 扩展

[English](free-vpn-browser.md)

Proxy Workbench 浏览器扩展只让当前浏览器通过已检测的免费代理、您自己的代理或本地网关连接。它免费开源，无需注册账号，也无需安装桌面软件，不需要管理员权限。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何加载浏览器扩展

1. 从[扩展指南](extension.zh-CN.md#下载压缩包)下载对应浏览器的 ZIP 压缩包（Chrome/Edge/Brave/Opera/Vivaldi/Yandex 或 Firefox 109+），并解压到一个会一直保留的文件夹中。
2. **Chrome、Edge、Brave、Opera：** 打开 `chrome://extensions`（或 `edge://extensions`、`brave://extensions`、`opera://extensions`），开启 **开发者模式**，点击 **加载已解压的扩展程序**，然后选择包含 `manifest.json` 的文件夹。
3. **Firefox：** 打开 `about:debugging#/runtime/this-firefox`，点击 **临时加载附加组件**，选择 `manifest.json`（Firefox 关闭后会移除临时附加组件，重启后需重新加载）。
4. 点击扩展图标，选择 **免费且已检测**（或 **自己的代理** / **本地网关**），选择 **国家/地区**，然后点击 **连接**。
5. 阅读一次免费代理提示，等到图标角标显示 **ON**，用完后点击 **断开连接**。

免费代理由陌生人提供，仅传输 `https://` 和 `wss://`（选定网站上的普通 `http://` 会被阻止）。切勿通过它们输入密码或访问银行网站（[它安全吗？](is-it-safe.zh-CN.md)）。您还可以选择 **仅此网站**、**仅此标签页**（Firefox）、**仅限列表中的网站**、**绕过代理** 以及 **连接时限制 WebRTC**（[完整指南](extension.zh-CN.md)）。

## 浏览器扩展能保护电脑上的其他程序吗？

不能。浏览器扩展只是该浏览器的代理，不是整台设备的 VPN。其他浏览器和桌面应用会直接连接。要保护整台电脑，请安装桌面版应用（[连接指南](connect.zh-CN.md)、[整台电脑](whole-computer.zh-CN.md)）。

## 为什么还没有上架 Chrome 应用商店或 Firefox 附加组件？

扩展目前尚未上架浏览器商店，因此需要从官方 ZIP 压缩包手动加载。更新不会自动推送：下载新压缩包，替换同一文件夹中的文件，然后重新加载扩展卡片。

## Mac 上的 Safari 怎么办？

这两个压缩包都不适用于 Safari，因为 Safari 需要独立的原生扩展和 Apple 签名。请改用 Mac 桌面版应用，Safari 会自动使用它的系统代理（[Mac Safari 指南](safari-mac.zh-CN.md)）。

## 如果还是不行

- **无法开启开发者模式。** 公司或学校策略阻止在此浏览器中手动加载扩展。
- **尝试 12 次后仍未找到可用代理。** 请换一个国家/地区，点击 **刷新列表**，或稍后再试。
- **银行网站或本地网站打不开。** 将其域名添加到 **绕过代理**，然后点击 **保存**。
- **GitHub 和镜像被屏蔽。** 请改用 **自己的代理** 或 **本地网关** 模式。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
