---
layout: guide
lang: zh-CN
title: "我没有密钥，也没有服务器"
description: "不用密钥、服务器，也不用注册账号，免费打开被屏蔽的网站。"
entrance: open
order: 3
---

# 我没有密钥，也没有服务器

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的版本。** 版本号写在应用页面的最下方。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，应用里就还没有这些按钮。
<!-- {% endcomment %} -->

应用会试着自己打开网站，不用密钥，也不经过任何人的服务器。这是免费的。它对有些屏蔽管用，对有些不管用，所以要试一试才知道。

**要找的按钮：查找方法**

## 操作步骤

1. 打开 Proxy Workbench，在左侧选择 **开放互联网**。第一次使用时，点击 **打开被屏蔽的网站**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../download-warnings.md#if-your-system-warns-about-a-download)（英文页面）。
2. 点击 **我没有密钥**。这时会列出几种方法。
3. 点击 **不用服务器打开网站**，输入网站的地址。
4. 点击 **查找方法**。应用会一个接一个地尝试几种方法。如果有一种管用，您会看到一条以 **已开启。** 开头的消息。消息里有一些数字，您不用管。
5. 在这条消息下面点击 **用于浏览器和大多数程序**。第一次使用时，应用会下载自己还缺的一个组件，大约 20 MB。
6. 等到出现 **已连接，可以打开网站了**，再打开那个网站。

<!-- screenshot: ../assets/screenshots/open/no-key-found.png | alt: 已找到打开网站的方法，可以看到“用于浏览器和大多数程序”按钮 -->

还想打开另一个网站？请为它重复第 3 步到第 5 步。其他网站都和以前一样直接打开。用完后，请点击 **断开连接**。

**它不能隐藏什么。** 网站仍然能看到您的 IP 地址，运营商也能看到您去了哪些网站。IP 地址就是您这条网络连接的编号。从它能看出您用的是哪家运营商、大概在哪个城市，但看不出您住在哪条街。

*想知道原理吗？* 很多屏蔽是靠网站的名称来识别网站的。应用把名称拆成几段发送，有些过滤系统就认不出来了。

## 如果没有成功

**“没有方法能打开该网站”** 的意思是，您需要借助别人的服务器。请按顺序试试下面这些方法。

- **Tor。** 免费、保护隐私，但是慢。您需要从 [torproject.org](https://www.torproject.org/) 下载 Tor Browser。Tor 的官网也打不开？请给 gettor@torproject.org 发一封邮件，只写 `windows` 或 `osx`（Mac 电脑）这一个词，Tor 项目的自动程序会回信给您下载链接。装好后回到这里，在同一个列表里打开 **Tor**，点击 **开启**。等它提示 Tor 已开启，再点击上方的大按钮 **连接**。运营商可能会发现您在用 Tor，但看不到您打开了哪些网站。
- **免费的 Cloudflare WARP 密钥。** 它在页面底部的 **更多** 里。请阅读条款，勾选方框，点击 **获取密钥**，再点击 **连接**。屏蔽 VPN 的网络往往也会屏蔽它。
- **在国外的亲戚朋友。** 他们可以[把自己的网络分享给您](help-relatives.zh-CN.md)。
- **[您自己的服务器](own-server.zh-CN.md)。** 要花钱，但除了您，没有别人使用它。
- **公共服务器。** 这是最后的选择，因为开这些服务器的是陌生人。服务器的主人能看到您打开了哪些网站。千万不要通过它们输入密码或打开网上银行。

如果只有银行和政务网站能打开，请看[只能打开少数获准的网站](allowed-sites-only.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
