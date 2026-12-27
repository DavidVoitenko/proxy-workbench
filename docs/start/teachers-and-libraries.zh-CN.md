---
layout: guide
lang: zh-CN
title: "给老师和图书馆员的说明"
description: "在没有管理员权限的公用电脑上设置 Proxy Workbench，并向访客说明安全用法。"
entrance: open
order: 4.9
---

# 给老师和图书馆员的说明

[English](teachers-and-libraries.md)

您负责管理学校或图书馆的公用电脑，希望在没有管理员权限的情况下干净地配置应用，并向大家说明如何安全使用。

1. 先核对当地规定。查看学校或图书馆的规定（[能在工作时使用 Proxy Workbench 吗？](use-at-work.zh-CN.md)、[无账号、无广告](no-account-no-ads.zh-CN.md)）；如果是受托管电脑，更改网络设置前请先咨询 IT 管理员。
2. 使用无需管理员权限的便携版。将 Windows 便携版 ZIP 包解压到有写入权限的用户文件夹，或在 Linux 上运行 AppImage；两者都不会安装系统服务（[便携模式](../program/portable.md)）。请先核对 SHA-256 校验和（[下载警告](../program/download-warnings.md)）。
3. 为每位访客提供独立的访客会话。不要在公用电脑上保存密码或个人服务器链接。使用完毕后，点击 **断开连接**，退出应用，并结束访客会话。[清理命令](../privacy.md)会保留设置、个人条目、备份和浏览器数据。
4. 告诉大家三条简单规则。免费服务器属于陌生人，只用于浏览公开内容，不要用于输入密码、登录邮箱或网银（[安全吗？](is-it-safe.zh-CN.md)）。遇到[证书错误](certificate-error.zh-CN.md)的网页请立即关闭。用完请点击 **断开连接**（[关闭或卸载任意 VPN](turn-off-vpn.zh-CN.md)）。
5. 帮助访客在自己的设备上安全上手。您可以演示无需网络请求的内置浏览器示例，或离线传递已校验的安装文件（[离线传递应用](without-internet.zh-CN.md)）。

## 如果还是不行

如果文件消失，请检查文件夹写入权限以及杀毒软件隔离区（[下载警告](../program/download-warnings.md)）。如果网络只放行少数网站，请查看[只有允许的网站能打开](allowed-sites-only.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
