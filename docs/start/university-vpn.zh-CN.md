---
layout: guide
lang: zh-CN
title: "同时使用大学 VPN 和 Proxy Workbench"
description: "保留校园 VPN 访问学习网站，同时通过 Proxy Workbench 在浏览器中打开其他网站。"
entrance: open
order: 38
---

# 同时使用大学 VPN 和 Proxy Workbench

[English](university-vpn.md)

您需要保持大学 VPN 开启以访问校园门户和图书馆期刊，同时又想通过 Proxy Workbench 打开其他网站，并且不让两个 VPN 相互干扰。

1. 先查看所在大学的网络规定（[可以在工作中使用 Proxy Workbench 吗？](use-at-work.zh-CN.md)）。像平时一样连接大学 VPN。
2. 打开 Proxy Workbench，进入 **互联网 → 所有方式与设置 → 选择哪些网站走连接**。
3. 选择 **浏览器和大多数程序**，并保持 **整台电脑** 关闭。这样 Proxy Workbench 只会使用系统代理，不会影响大学隧道。
4. 选择 **除以下网站外的全部**，每行填写一个大学域名（门户、邮箱、图书馆），然后点击 **保存**。这些网站会直接通过您的大学 VPN 访问。
5. 返回 **互联网** 并点击 **连接**。如果您尝试过 **整台电脑** 并遇到冲突，请点击 **仅连接浏览器**。如果横幅提示存在另一个 VPN，请点击 **指定工作网站** 检查您的列表。

使用网站例外列表时，请保持 **始终隐藏我的地址** 关闭；开启后，例外列表会被忽略。

切勿通过陌生人的免费服务器访问大学账户、考试系统或内部资源（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。在 Windows 和 Linux 上，您也可以在 **不使用 VPN 的程序** 中排除某个桌面应用（[让一个程序通过 VPN 连接](one-program.zh-CN.md)）；在 macOS 上请使用上面的网站列表。

## 如果还是不行

- **校园门户要求重新登录或拒绝该地址。** 把大学的所有子域名都添加到 **除以下网站外的全部**，保存后刷新页面。
- **大学 VPN 阻止更改本地代理。** 请联系校园 IT 服务台，不要尝试绕过受管网络策略。
- **仍然冲突。** 请参考 [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)，或查看[已连接，但什么都打不开](connected-but-nothing-opens.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
