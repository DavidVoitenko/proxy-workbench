---
layout: guide
lang: zh-CN
title: "卸载应用"
description: "先恢复电脑原来的设置，再删除程序和数据。"
entrance: open
order: 13
---

# 卸载应用

[English](remove-the-app.md)

不再需要 Proxy Workbench 了？先让它恢复电脑原来的设置，再删除应用。

## 在电脑上操作

1. 打开应用，选择 **互联网**，然后点击 **断开连接**。
2. 点击 **所有方式与设置**，再点击 **选择哪些网站走连接**。取消勾选 **电脑启动时自动连接**，然后点击 **保存**。
3. 您在这里设置过 Telegram 吗？请在 Telegram 中依次选择 **设置 → 高级 → 连接类型**，然后选择 **禁用代理**。
4. 退出应用：Mac 用户点击时钟旁菜单中的退出选项；Windows 用户在“开始”菜单中选择 **退出 Proxy Workbench**。
5. 删除程序。
   - **Windows：** 打开 **设置 → 应用 → 已安装的应用**，找到 **Proxy Workbench**，然后点击 **卸载**。如果使用的是便携版，请删除它的文件夹。
   - **Mac：** 在“应用程序”中将 **Proxy Workbench** 拖到废纸篓。
   - **Linux：** 删除 AppImage 文件。
6. 您的链接、代理和结果仍保存在电脑上。不需要了吗？也可以删除[数据文件夹](new-computer.zh-CN.md#操作步骤)。

应用曾帮您设置服务器吗？请在第 4 步之前，按[这里的说明](own-server.zh-CN.md#如果还是不行)点击 **从服务器移除**。然后到主机服务商的网站取消租用，否则还会继续收费。

## 在手机上操作

- **Android：** 打开 Workbench VPN，点按 **断开连接**，然后像删除其他应用一样将它删除。
- **iPhone：** 从 App Store 删除应用。如果您使用的是免安装应用的方式，请打开 **设置 → Wi-Fi**，点按当前网络旁的“i”，再依次选择 **配置代理 → 已关闭**。

## 如果没有成功

- **无法上网了。** 重新安装并启动应用，让它[恢复电脑原来的设置](it-does-not-work.zh-CN.md#完全上不了网)，然后再删除一次。
- **Telegram 连不上。** 它的代理还开着，请按第 3 步操作。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
