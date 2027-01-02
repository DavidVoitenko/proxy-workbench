---
layout: guide
lang: zh-CN
title: "帮助他人连接互联网"
description: "在 Proxy Workbench 中运行 Tor 的 Snowflake 助手，并设置每日限额和运行时间。"
entrance: expert
order: 33.5
---

# 帮助他人连接互联网

[English](help-others-connect.md)

您的网络开放畅通，希望帮助受限网络中的人连接 Tor，同时不让网站看到您的 IP 地址。

1. 从 Tor Project 安装 `snowflake-proxy`。请遵循 [Snowflake 独立程序安装指南](https://community.torproject.org/relay/setup/snowflake/)。如果您不想安装单独的程序，也可以改用 [Snowflake](https://snowflake.torproject.org/) 的浏览器扩展。其余步骤适用于独立程序。
2. 在 Proxy Workbench 中打开助手页面。前往 **互联网 → 所有方式与设置 → 与他人共用 → 帮助陌生人**。
3. 选择程序文件。如果 Proxy Workbench 没有自动找到 `snowflake-proxy`，请点击 **选择…** 并选中该文件。如果您还没有这个文件，该页面会显示 **打开 Snowflake 网站**。
4. 设置限额。输入 **同时服务的人数**（1 到 100），可选填 **每日流量，MB** 限额，以及可选的本地时间段（**开始时间** 和 **结束时间**）。不要勾选 **使用电池时也运行** 和 **按流量计费的网络也运行**，即可在这些情况下自动暂停。
5. 查看警告并开启。点击 **查看将要更改的内容**，阅读警告（您帮助的人和 Tor Project 会看到您的 IP 地址；网站看到的是 Tor 出口服务器；上传可能会变慢），勾选 **我已阅读并愿意提供帮助**，然后点击 **开始帮助**。
6. 随时停止或修改限额。点击 **停止帮助** 即可暂停并修改设置。如果想直接帮助朋友或离线传递应用，请参阅[与亲近的人共享互联网](help-relatives.zh-CN.md)和[无网络传递应用](without-internet.zh-CN.md)。

## 如果还是不行

请确保您选中的是真正的 `snowflake-proxy` 可执行文件。两个时间字段要么都填，要么都留空以全天帮助。严格的 NAT 或防火墙可能会阻止中继；更多选项请参阅[让他人接入](../vpn/access-for-others.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
