---
layout: guide
lang: zh-CN
title: "Windows 7：从较新的电脑共享 VPN"
description: "让 Windows 7 电脑的浏览器通过家里较新电脑上运行的 Proxy Workbench 上网。"
entrance: open
order: 40
---

# Windows 7：从较新的电脑共享 VPN

[English](windows-7.md)

Proxy Workbench 无法在 Windows 7 上运行，因此较旧的 Windows 7 电脑可以借用同一家庭网络中较新电脑上的 VPN。

1. 在同一家庭网络中较新的 Windows、macOS 或 Linux 电脑上打开 Proxy Workbench，进入 **互联网** 并点击 **连接**。
2. 打开 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → 电视和游戏机 → 游戏机，或可设置代理的电视**，然后点击 **显示地址和端口**。记下 **地址** 和 **端口**（通常是 `8888`、`8080` 或 `3128`）。
3. 将 Windows 7 电脑连接到同一个家庭路由器（Wi-Fi 或网线，不要连接访客网络）。
4. 在 Windows 7 上打开 **控制面板 → 网络和 Internet → Internet 选项 → 连接 → 局域网设置**。
5. 勾选 **为 LAN 使用代理服务器**，填入较新电脑的 **地址** 和 **端口**，勾选 **对于本地地址不使用代理服务器**，然后连续点击两次 **确定**。
6. 在 Windows 7 上打开一个网页（第一次可能打不开），在较新电脑上点击 **是，允许**，然后刷新页面。

[Microsoft 已于 2020 年 1 月结束对 Windows 7 的安全更新](https://learn.microsoft.com/en-us/lifecycle/products/windows-7)。请不要在 Windows 7 上使用网银、输入邮箱密码或登录敏感账户，也不要通过陌生人的免费服务器发送登录信息（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。

部分程序会忽略 Windows 的局域网代理设置。在 Firefox 中，请选择 **使用系统代理设置**，或填写相同的地址和端口。当较新电脑关机或停止共享时，请在 Windows 7 上取消勾选 **为 LAN 使用代理服务器**，以便恢复正常上网。

## 如果还是不行

- **较新电脑没有提示是否允许。** 请确保两台电脑连接的是同一个非访客网络。如果较新电脑的防火墙询问是否允许传入连接，请选择允许。
- **之前能用，重启后不行了。** 路由器可能给较新电脑分配了新地址。查看应用页面并更新 Windows 7 上的地址。
- **停止共享后无法上网。** 在 Windows 7 的 **局域网设置** 中取消勾选 **为 LAN 使用代理服务器**。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
