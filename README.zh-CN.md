<!-- Generated. Edit packaging/readme/zh-CN.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**一款免费应用，做两件事：打开您所在地被屏蔽的网站，找到真正能用的代理。** 它在您的电脑上运行，找到有响应的服务器或代理，让您的浏览器和其他程序通过它上网。代码开源，不需要注册账号。

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · **简体中文**

<table>
<tr>

<td width="50%" valign="top">

### 打开被屏蔽的网站

在您的网络里，新闻网站、聊天应用或其他服务打不开。

**1.** 在 **开放互联网** 中粘贴密钥，点击 **添加密钥**。密钥是一行类似 `vless://…` 的文字，来自 VPN 服务、朋友或您自己的服务器。

**2.** 点击 **连接**（第一次是 **下载并连接**），等到出现 **已连接**。

**3.** 没有密钥？点击 **我没有密钥**，选择其他方法。

**[下载 →](#download)**

</td>

<td width="50%" valign="top">

### 查找可用代理

代理会从另一个地址把您的请求转给网站。适合测试、脚本和家用服务器。

**1.** 打开 **扫描 → 快速开始**，选择用途，或者填写您获准测试的网站。

**2.** 点击 **查找并检测**。应用会测试公开列表里的地址，最多用三分钟。

**3.** 点击 **复制**，或者把 **轮换网关** 给出的那一个地址填到您的程序里。

**[试用在线演示 →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[下载 4.0.0](#download)** · [用户手册](docs/manual.en.md) · [全部指南](docs/README.md) · [网站](https://davidvoitenko.github.io/proxy-workbench/)

## 它能做什么

### 打开被屏蔽的网站

- **[密钥和订阅](docs/start/i-have-a-key.md)。** VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、WireGuard。应用会选用最快的，失效时自动更换。
- **由您选择网站。** 哪些流量走密钥，由您决定：全部，只有您列出的网站，或者除您列出的网站（例如您的银行）以外的全部。
- **[没有密钥](docs/start/no-key.md)。** 直接打开部分网站，恢复 [Telegram](docs/start/telegram.md) 消息，或者使用 Cloudflare WARP、公共服务器或 Tor（需要已安装 Tor Browser）。
- **[网站为什么打不开](docs/start/site-does-not-open.md)。** 告诉您可能的原因，以及有什么办法可以试。[只能打开获准网站](docs/start/allowed-sites-only.md)的地方也有说明。
- **[您自己的服务器](docs/start/own-server.md)。** 租一台装有 Debian 或 Ubuntu 的服务器。应用会先列出每一处改动，再进行设置。
- **手机和家人。** [Android](docs/start/phone-android.md)、[iPhone](docs/start/phone-iphone.md)、[装在 U 盘里的应用](docs/start/without-internet.md)，还可以[把您的网络分享给亲友](docs/start/help-relatives.md)，前提是您的运营商允许别人连接到您。
- **[不管用？](docs/start/it-does-not-work.md)** 找到您看到的提示，看看该点哪里。

### 查找可用代理

- **[收集](docs/start/find-free-proxies.md)。** 112 个公开列表一开始就已启用。您还可以添加[自己的列表](docs/start/check-my-list.md)和付费代理。
- **检测。** 向您获准测试的网站发送真实请求，告诉您响应时间、国家和每次失败的原因。也可以在电脑或 NAS 上按计划检测。
- **[使用](docs/start/one-address.md)。** 一个地址 `127.0.0.1:8899`，HTTP 和 SOCKS5 都能用，代理由应用替您更换。可以导出为 TXT、CSV 或 JSON。
- **[自动化](docs/start/api-mcp-n8n.md)。** 脚本、AI 智能体和 n8n。

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Proxy Workbench 的结果表，显示每个代理的响应时间和检测结果" width="900"></a>

*代理检测的结果。 点击截图，用示例数据体验界面。*

<a id="download"></a>

## 下载 4.0.0

在 Windows 和 Mac 上不需要再安装别的东西。 第一次连接被屏蔽的网站时，应用会从 GitHub 下载一个组件，大约 20 MB。 要更新？请先[保存一份您的数据](docs/storage.md#copy-a-workspace-in-desktop)。

> **4.0.0 的 Mac 版和 Windows 版没有发布者签名。** Windows 和 macOS 会为此显示警告。 请先确认文件没有被人调换：它的 SHA-256（相当于文件的指纹，共 64 个字符）必须与 [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) 中对应的那一行一致。 如果找不到校验和，或者校验和不一致，**不要打开文件**。 校验和一致，并不能证实发布者的身份。 [系统发出警告时怎么办](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>怎样核对 SHA-256</summary>

把 `FILE` 换成文件的名称。

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

请选您那一行的第一个文件。在苹果菜单的 **关于本机** 中可以看到芯片或处理器的名称。

| 系统 | 下载 |
| --- | --- |
| Windows（x64，几乎所有电脑） | [安装程序](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [便携版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac，Apple 芯片（M1 及更新） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac，Intel 处理器 | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+（ARM64，大多数手机） | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux，Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [安装方法](docs/manual.en.md#install) |

[全部下载](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [源代码](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## 它不能保证什么

- 没有哪种方法能打通所有网络。在只能打开获准网站的地方，结果取决于服务器的地址、地区和运营商。
- 本项目不运营服务器，也不出售密钥。公共服务器和免费代理由陌生人运营：千万不要通过它们输入密码或打开网上银行。
- 这不等于匿名。服务器的主人能看到您访问了哪些网站，出租服务器的公司通常也知道是谁租的。
- “通过检测”只针对那个网站和那一刻。
- 关于 VPN 和被屏蔽网站的法律，各国不同，也会变化。请先了解哪些规定适用于您。
- 并非所有功能都在真实网络中测试过，Android 应用还从未在真实手机上测试过。目前的结果（俄文）：[代理](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)、[VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)。

## 隐私

没有账号，不收集使用统计，也不会自动发送崩溃报告。密钥和结果都留在您的电脑上。<br>
您连接的网站、服务器和代理能看到您的请求。[详细说明](docs/privacy.md)

## 面向开发者

- **[API](docs/api.md)。** 通过本地 HTTP 启动检测、读取结果。
- **[MCP](docs/mcp-status.md)。** 供 AI 智能体使用的本地服务器，默认只能读取。
- **[n8n](docs/n8n.md)。** 社区节点 `n8n-nodes-proxy-workbench`。
- **[Docker](docs/docker.md)。** 在服务器或 NAS 上运行检测程序、API 和网关。
- **[命令行](docs/guide.md)。** Python 包中用 `proxy-workbench --help`，Windows 上用 `proxy-workbench-cli --help`，前提是安装时把它加入了 PATH。

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## 参与项目

第一次来？可以挑一个带 [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) 标签的任务。每个任务都写明了涉及的文件和检查结果的方法。欢迎在 [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) 中用英文或俄文提出问题和想法。具体步骤见 [CONTRIBUTING.md](CONTRIBUTING.zh-CN.md)。

感谢每一位帮助过我们的人：

[![贡献者](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## 许可证

[MIT](LICENSE)。Android 应用有自己的许可证：[GPL-3.0](native/android-vpn/LICENSE)。

[更新记录](CHANGELOG.md) · [计划](docs/next.zh-CN.md)
