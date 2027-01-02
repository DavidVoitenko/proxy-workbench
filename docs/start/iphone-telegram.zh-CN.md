---
layout: guide
lang: zh-CN
title: "通过 Telegram 在 iPhone 上设置 VPN"
description: "从机器人获取配置或二维码、在 Safari 中打开设置页面，或添加亲友分享的服务器。"
entrance: open
order: 14.8
---

# 通过 Telegram 在 iPhone 上设置 VPN

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

打开 [Mini App](https://t.me/ProxyWorkbenchBot?startapp)，或发送 `/start` 并轻点 **iPhone 上的 VPN**。命令 `/iphone` 可直接打开设置卡片。如果 Telegram 无法打开，请在 Safari 中打开 [iPhone 页面](https://proxyworkbench.com/iphone.zh-CN.html)。

## 三步开启免费 VPN

1. 轻点 **1. 安装应用**，从 App Store 安装免费的 **sing-box** 应用。
2. 返回 Telegram 并轻点 **2. 添加到 sing-box**。如果页面停留在 Telegram 内置浏览器中，请打开菜单并选择 **在 Safari 浏览器中打开**。轻点 **添加到 sing-box**，允许 Safari 打开该应用并确认导入。在 sing-box 中轻点 **导入**，再轻点 **创建**。
3. 首次使用时，在 sing-box 中轻点 **安装网络扩展**，再轻点 **允许**，并输入 iPhone 密码。选择新配置并轻点 ▶︎。应用会自动切换服务器。使用同一个开关即可关闭 VPN。

在 Mini App 中，轻点步骤编号可标记为已完成，绿色按钮会进入下一步。请在 sing-box 中开启 VPN。

**需要指定国家或地区？** 在第 2 步之前，轻点 **选择国家** 或发送 `/country`。上次检查时响应最快的国家或地区排在前面，旁边的数字表示有响应的服务器数量。输入名称或国家代码，选择国家或地区后再轻点 **添加到 sing-box**。如需清除选择，请选择 **所有国家/地区**。在 Mini App 中，轻点星标可在本设备收藏，再次轻点即可取消收藏。

机器人会显示有响应的服务器数量以及上次检查距今的时间（UTC）。[配置](iphone-auto-switch.zh-CN.md)中包含其中一部分经过挑选的服务器。如果列表已超过一天未更新，请刷新列表。如果某个国家或地区暂时消失，请选择其他国家或地区或稍后再试。

**为另一部手机设置？** 轻点 iPhone 卡片上的 **QR**。在另一部手机上用相机扫描二维码，或在 sing-box 中选择 **新建配置 → 扫描二维码**。也可以将说明文字中的地址添加为远程配置。包含所有国家或地区的文件是 `iphone.json`，单个国家或地区的文件是 `servers/CC.json`。

**无法连接？** 轻点 **还是不行？** 或发送 `/help`，按提示逐项排查。请参阅[无法使用时怎么办](it-does-not-work.zh-CN.md)，或尝试[其他 iPhone 应用](iphone-without-computer.zh-CN.md)。

使用 `/check` 可以对比 IP 地址。连接前轻点第一行，在 sing-box 中开启 VPN 后再检查第二行。仅凭 IP 地址变化还不能证明 VPN 已开启。命令 `/proxy` 会提供一个仅用于 Telegram 的代理。请在 Telegram 中确认使用，需要关闭时可在 Telegram 的代理设置中操作。

**告诉朋友** 会打开聊天选择器。卡片中只包含指向机器人的公开链接，由您自行选择接收者并确认发送。其他设备请使用 `/android` 和 `/desktop`。

**频道在哪里？** 项目动态和新版本都会发布在 Telegram 频道 [@ProxyWorkbench](https://t.me/ProxyWorkbench)。频道只发消息，机器人负责设置。可在机器人首页（**网站** 旁）或在轻点 **可以用了** 后的 **告诉朋友** 旁找到 **频道动态**。在 Mini App 中，打开 **帮助** 并找到 **在线关注我们**。命令 `/links` 会列出频道、[网站](https://proxyworkbench.com/)、GitHub、YouTube、TikTok 和 Instagram。只有在您轻点后才会打开对应链接。

## 使用亲友分享的服务器

私人机器人的所有者会发给您一个一次性邀请码。在私聊中发送 `/start`、一个空格和该邀请码，然后从回复中复制服务器链接。在 Karing 中选择 **添加配置** 和 **从剪贴板导入**，或从另一台屏幕扫描二维码。该链接已包含密钥，请妥善保管，不要粘贴到任何网站上。

机器人在所有者的电脑开机时最多运行 8 小时。发送 `/stop` 可放弃访问权限，之后将不再收到包含服务器的回复。只有服务器所有者能撤销您已收到的密钥。如需运行您自己的机器人，请参阅[所有者设置指南](../../packaging/community/telegram-bot.md)。

## 隐私与帮助

- 免费服务器由陌生人运营，他们能看到您打开了哪些网站。请避免通过这些服务器输入密码或使用网上银行。
- 本机器人运行在 Telegram 服务器上，会使用您的聊天编号和语言进行回复，并保留一分钟的请求计数。轻点 **可以用了** 后，菜单会记住这一状态，不再重复提示加星。机器人不保留聊天记录。
- Mini App 会从 `telegram.org` 加载 Telegram Web App 脚本，并从 GitHub 读取服务器列表，GitHub 会看到您的 IP 地址。只有在您轻点 **检测** 时，Cloudflare 才会看到您的 IP 地址。检测结果仅保留在当前打开窗口的内存中。机器人绝不会索要您的电话号码、密码或登录验证码。
- 如果 Telegram 无法打开，请使用 [Safari](https://proxyworkbench.com/iphone.zh-CN.html) 或[免费的 Telegram 代理指南](free-telegram-proxy.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
