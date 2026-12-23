---
layout: guide
lang: zh-CN
title: "换一台电脑继续使用"
description: "代理、设置和结果都在一个文件夹里。复制这个文件夹，就能接着使用。"
entrance: open
order: 12
---

# 换一台电脑继续使用

[English](new-computer.md)

您的代理、服务器、设置和结果都在一个文件夹里。复制这个文件夹，就能接着使用。

## 操作步骤

1. 在旧电脑上退出应用：Mac 用户点击时钟旁菜单中的退出选项；Windows 用户在“开始”菜单中选择 **退出 Proxy Workbench**。只关闭应用窗口还不够。
2. 打开下表中的文件夹，再返回上一级。把整个 `proxy-workbench` 文件夹复制到 U 盘。
3. 在新电脑上[下载应用](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，并[按说明做好准备](../program/download-warnings.md#if-your-system-warns-about-a-download)，但先不要启动。
4. 把 `proxy-workbench` 文件夹放到表格所列的位置。
5. 启动应用。您的代理和设置都在。点击 **连接**。
6. 删除 U 盘里的副本。

| 系统 | 文件夹位置 | 打开方法 |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | 将这行文字粘贴到任意文件夹的地址栏，然后按 Enter |
| Mac | `~/Library/Application Support/proxy-workbench` | 在 Finder 中按 Cmd+Shift+G，然后粘贴这行文字 |
| Linux | 与 AppImage 文件放在一起，文件夹名称与文件相同，并以 `.profile` 结尾 | 将文件和这个文件夹一起复制 |

**请注意。** 文件夹里有您的链接和密码。不要通过邮件发送，也别把 U 盘随手放在外面。

## 如果没有成功

- **找不到这个文件夹。** 您用的是 Windows 便携版吗？数据在程序旁边的 `data` 文件夹里，请复制它。或者您以前选过其他位置：应用会在 **使用说明** 中显示位置。
- **新电脑上的应用是空的。** 文件夹放错了位置，或套在另一个同名文件夹里。退出应用，对照表格重新放好，再启动应用。
- **应用又要求登录。** 系统自行保存的登录信息仍在旧电脑上。请重新输入一次。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
