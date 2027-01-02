---
layout: guide
lang: zh-CN
title: "免注册免费 Windows VPN（Windows 10/11）"
description: "在 Windows 10 或 11 上安装 Proxy Workbench，无需账号或广告，核对文件校验值后一键连接。"
entrance: open
order: 61
---

# 免注册免费 Windows VPN（Windows 10/11）

[English](free-vpn-windows.md)

Proxy Workbench 是一款适用于 Windows 10 和 11（64 位）的免费开源 VPN，无需账号、无广告、无需证件。点击 **连接** 后，应用会查找可用的服务器或代理，并让浏览器设置便于随时恢复。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在 Windows 上连接

1. 打开 **设置 → 系统 → 关于 → 系统类型**。在[下载页面](https://proxyworkbench.com/download.zh-CN.html)上，x64 处理器请选择文件名包含 `windows-x64` 的文件。如果是 ARM 处理器且版本提供了 `windows-arm64`，请选择它。Windows 11 ARM 版也可以通过模拟运行 x64 版本，Windows 10 ARM 版则不行。
2. [核对该文件的 SHA-256 校验值](../program/download-warnings.md)。在您自己的 Windows 账户下运行以 `setup.exe` 结尾的安装程序，保留默认文件夹即可，安装不需要管理员权限。也可以[用一条命令安装](connect.zh-CN.md#one-command)。
3. 打开 Proxy Workbench，在左侧选择 **互联网**，点击 **连接**。
4. 阅读首次关于免费服务器的提示：这些服务器由陌生人运行，他们能看到您打开的网站。点击 **明白，连接**，或点击 **仅不使用他人的服务器** 来跳过它们。
5. 等待显示 **您已连接** 或 **已开启，不经过服务器**。对于浏览器以外的应用，请开启[**整台电脑**](whole-computer.zh-CN.md)。使用完毕后点击 **断开连接**。

免费服务器属于陌生人：适合浏览公开网页和看视频，不适合输入密码、登录银行或处理工作文档（[它安全吗？](is-it-safe.zh-CN.md)）。源代码基于 AGPL-3.0-only 协议开源。

## 为什么 Windows SmartScreen 会提示警告？

对于未签名的程序，SmartScreen 可能会显示“未知发布者”。如果校验值一致、您信任来源，且唯一警告只是“未知发布者”，请点击 **更多信息 → 仍要运行**。如果杀毒软件报出具体威胁，请立即停止并[检查该警告](../program/download-warnings.md)。请保持防护开启。

## 如何免安装运行 ZIP 压缩包

右键选择 **全部解压缩**，然后打开解压文件夹中的 `proxy-workbench-gui.exe`。请将所有文件放在一起，包括 Mihomo 压缩包。如果直接在 ZIP 内部运行程序，它会提示您先解压。默认情况下，ZIP 版和安装版会共用当前 Windows 用户的 `%LOCALAPPDATA%\proxy-workbench` 数据目录。其他用户可登录自己的 Windows 账户来使用独立配置。

想把数据放在程序旁边？首次启动前，请将 ZIP 解压到 OneDrive 以外的私有本地文件夹中，在该文件夹打开 PowerShell 并运行 `.\proxy-workbench-cli.exe --portable`。之后该文件夹也会保存您的设置，请妥善保管。如果 OneDrive 将文件设为仅联机可用，请完整下载 ZIP 后重新解压到空的本地文件夹。

## 如何更新或卸载

关闭浏览器标签页后，应用仍会继续运行。更新前请先保存工作并点击 **断开连接**。如果安装程序询问是否关闭应用，点 **是** 继续更新，点 **否** 保持应用运行。您也可以通过 **开始 → 退出 Proxy Workbench** 关闭应用。请等待已打开终端中的命令全部结束。

从 **设置 → 应用** 卸载时，如果询问是否删除数据且您想保留服务器和设置，请选择 **否**。如果也要一并删除，请先[恢复电脑设置并删除数据](remove-the-app.zh-CN.md)。对于 ZIP 版，之后可以直接删除解压后的文件夹。

## 支持 Windows 7 或智能应用控制吗？

运行 Windows 7 的旧电脑可以改用同一家庭网络中较新电脑共享出来的连接（[Windows 7 指南](windows-7.zh-CN.md)）。如果智能应用控制阻止了未签名应用，请保持防护开启，改用另一台电脑或 [Android 手机](phone-android.zh-CN.md)。

## 能只让一个 Windows 程序走 VPN 吗？

可以。在 **所有方式与设置 → 选择哪些网站走连接 → 程序** 下，选择 **仅这些程序走 VPN**，添加该程序，然后开启 **整台电脑的所有程序（VPN）**（[详情](one-program.zh-CN.md)）。

## 如果还是不行

- **杀毒软件删除了以 `mihomo-` 开头的文件。** 请核对[文件名和警告说明](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)，不要关闭杀毒软件。
- **只有浏览器走 VPN。** 请开启[**整台电脑**](whole-computer.zh-CN.md)，并确认 Windows 权限对话框。
- **休眠或切换 Wi-Fi 后。** 等待网络重新连上，并在 **互联网** 中查看状态。如果网络要求先登录认证，请按应用提示操作。排查期间请保持断网保护开启。
- **程序崩溃或断电后无法上网。** 注销、重启或关机时，应用会自动恢复之前的代理设置。如果是崩溃或断电，请在同一个 Windows 账户下重新打开同一份程序，应用会尝试恢复该连接之前的代理。如果出现恢复提示，请点击 **检查恢复**，确认设置后再点击 **恢复之前的设置**。如果是其他程序改了代理，请打开[使用 VPN 后修复网络](fix-internet.zh-CN.md)并点击 **检查**，这不会做任何改动。已经删掉应用了？请在 Windows 中打开 **设置 → 网络和互联网 → 代理 → 使用代理服务器**，如果地址是 `127.0.0.1`，请关闭代理。
- **应用没有随 Windows 启动。** 请在应用中重新开启[登录时自动启动](../program/windows-login.md)，即使您之前在任务管理器里关掉过它。
- **工作代理和 IPv6。** 请保留公司设置和 IPv6。如果代理受策略或配置脚本控制，请向管理员咨询如何在该网络下使用 VPN。
- **Windows 上能打开网站，但 WSL 2 中打不开。** 在 Windows 11 内部版本 22621 或更高版本上，您可以单独[应用 WSL 2 设置](fix-internet.zh-CN.md#4-wsl-2-和-docker)，也可点击 **撤销** 还原。无论哪项更改，都请先保存工作并重启 WSL。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
