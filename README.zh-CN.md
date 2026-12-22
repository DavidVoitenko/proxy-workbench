<!-- Generated. Edit packaging/readme/zh-CN.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="明亮的小路通向发光的地球仪，旁边有一扇敞开的花园门、一台笔记本电脑和一部带大圆形电源按钮的手机" width="100%"></picture>

# Proxy Workbench

**一个应用，免费 VPN 和免费代理。按一下就能用，不用注册。**

按 **连接**：应用会自动寻找可用的连接方式。连上后，就能在浏览器中打开被屏蔽的网站。

Windows · macOS · Linux · Android · iPhone（从 App Store 下载应用）

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=version&amp;color=0f9d6b" alt="version" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=downloads&amp;color=0f9d6b" alt="downloads" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=license&amp;message=MIT&amp;color=0f9d6b" alt="license" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <b>简体中文</b></sub>

</div>

<a id="download"></a>

## 下载 4.0.0

选您那一行里的第一个文件。Windows 和 Mac 不用再安装其他东西。 首次连接时，应用会自动从 GitHub 下载另一个组件，约 20 MB。

<details>
<summary>Windows 或 macOS 提示文件有风险？了解如何检查并打开</summary>

Mac 和 Windows 版 4.0.0 没有发布者签名，因此系统会发出警告。 先确认文件没有被替换：由 64 个字符组成的 SHA-256 校验和，必须与 [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) 中对应的一行一致。 如果找不到校验和，或者校验和不一致，**不要打开文件**。 校验和一致，并不能证实发布者的身份。

把 `FILE` 换成文件名：

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[系统发出警告时该怎么做：分步说明](docs/download-warnings.md#if-your-system-warns-about-a-download). 您用的是哪款 Mac？点击 Apple 菜单中的 **关于本机**，就能看到芯片或处理器型号。 准备更新？请先[备份数据](docs/storage.md#move-to-another-computer)：退出应用，然后自行复制整个数据文件夹。内置备份不会保存您的 VPN 链接、自有服务器和已保存的代理。

</details>

| 系统 | 下载 |
| --- | --- |
| **Windows**（x64，几乎所有电脑） | [安装程序](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [便携版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**，Apple 芯片（M1 及更新型号） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**，Intel 处理器 | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 或更高版本（ARM64，适用于大多数手机） | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [三种连接方式，不用安装我们的应用](docs/start/phone-iphone.zh-CN.md) |
| 任何安装了 Python 3.11 或更高版本的系统 | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [安装说明](docs/manual.en.md#install) |

[全部下载](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [源代码](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

GitHub does not open for somebody? [Pass the app on without internet](docs/start/without-internet.zh-CN.md).

<p align="center"><a href="docs/start/connect.zh-CN.md"><img src="docs/assets/screenshots/open/connected.webp" alt="“互联网”页面显示已连接、所在国家和醒目的圆形按钮" width="76%"></a> <a href="docs/start/phone-android.zh-CN.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### 打开被屏蔽的网站

电脑和手机都能用的免费 VPN。

**1.** 打开应用，选择 **互联网**。

**2.** 按 **连接**。应用会先征求一次同意，之后才能使用免费服务器。

**3.** 等到出现 **您已连接** 或 **已开启，不经过服务器**，然后打开网站。

**[连接步骤说明 →](docs/start/connect.zh-CN.md)**

</td>

<td width="50%" valign="top">

### 查找可用代理

免费代理地址，可用于测试、脚本和程序。

**1.** 选择 **检测**，输入一个可以检测的网站；也可以留空。

**2.** 按 **查找**。应用只会留下确实能打开该网站的代理。

**3.** 按 **复制**，或者把一个会自动切换代理的地址交给您的程序。

**[查找代理步骤说明 →](docs/start/find-free-proxies.zh-CN.md)**

</td>

</tr>
</table>

## 免费使用，或连接自己的代理或服务器

无论怎么用，应用都是免费的。先试试一键连接。如果您想要一个固定地址，可以使用自己买的代理。买了 VPN？那就使用该 VPN 自带的应用。

|  | 免费服务器（由他人运营） | 自己的代理 | 自己的服务器，适合有经验的用户 |
| --- | --- | --- | --- |
| **费用** | 免费 | 按服务商的价格 | 向主机服务商租一台小服务器的费用 |
| **速度** | 每次都不同。应用会选择找到的最快服务器 | 通常比较稳定，具体取决于服务商 | 稳定，只有您自己使用 |
| **谁能看到您打开了哪些网站** | 运营服务器的人。使用免费代理或不经过服务器时，您的网络服务提供商也能看到 | 卖家和您的网络服务提供商 | 主机服务商能看到网站地址，也知道是谁付费 |
| **适合做什么** | 浏览网站、看新闻和视频。不适合输入密码或使用网银 | 日常使用、固定地址或选择特定国家 | 日常使用、收发邮件和工作，也可以与家人共用 |
| **如何开始** | [按一下按钮](docs/start/connect.zh-CN.md) | [粘贴卖家发来的那一行](docs/start/own-proxy.zh-CN.md) | [让应用帮您设置](docs/start/own-server.zh-CN.md) |

## 功能一览

| What it can do | On the computer | On an Android phone |
| --- | --- | --- |
| Open blocked sites with one button | ✓ | ✓ |
| Choose the country | ✓ | ✓ |
| Connect through your own proxy | ✓ | ✓ |
| Leave the bank outside the VPN | ✓ | ✓ |
| Find out why a site does not open | ✓ | ✓ |
| Find a way that AI services accept | ✓ |  |
| Bring Telegram back without a server | ✓ |  |
| Keep a reserve of servers for networks where only approved sites open | ✓ | ✓ |
| Find free proxies and check them on your sites | ✓ |  |
| One address for programs, with changing proxies behind it | ✓ |  |
| Pass the app on without internet | ✓ | ✓ |
| Connect again after a restart | ✓ | ✓ |
| Update itself | ✓ | ✓ |
| API, MCP, n8n and Docker | ✓ |  |

### 电脑上的 VPN

- **[按一下按钮](docs/start/connect.zh-CN.md)。** 应用会自动寻找可用方式：不经过服务器、通过免费服务器，或通过检测过的免费代理。
- **[国家/地区](docs/start/connect.zh-CN.md)。** 选择速度最快的，也可以从列表中挑选。
- **[自己的代理](docs/start/own-proxy.zh-CN.md)。** 粘贴卖家发来的那一行，再点击 **检查并连接**。
- **[服务器失效时](docs/start/connect.zh-CN.md)，**应用会自动切换到下一个可用的服务器。
- **[整台电脑或仅浏览器](docs/start/whole-computer.zh-CN.md)。** 您可以选择哪些程序使用 VPN。
- **[哪些网站走 VPN](docs/start/whole-computer.zh-CN.md)。** 可以全部使用、只让列表中的网站使用，也可以让除列表外的网站使用，例如网银。
- **[必须能打开的网站](docs/start/connect.zh-CN.md)。** 最多填写 8 个网站。应用只会通过能打开所有这些网站的方式连接。
- **[隐藏我的地址](docs/start/connect.zh-CN.md)。** 开启后，应用会跳过所有会让网站看到您真实地址的连接方式。
- **[断线时保持离线](docs/start/whole-computer.zh-CN.md)。** 默认关闭。开启后，浏览器中的网站会等待 VPN 恢复，不会绕过 VPN 打开。要让所有程序都这样，请同时开启 **整台电脑**。
- **[重启后自动连接](docs/start/connect.zh-CN.md)**：勾选 **电脑启动时自动连接**。如果开启了 **整台电脑**，请自行点击 **连接**；系统每次都会要求您授权。
- Mac 上可以使用**[时钟旁的菜单](docs/start/connect.zh-CN.md)**。在 Windows 上，请先开启 **高级模式**，再依次选择 **使用说明 → 后台层 → 显示系统托盘图标**，然后点击 **应用**。
- **[不用服务器打开网站](docs/start/site-does-not-open.zh-CN.md)。** 应用会把网站名称拆成几段发送，有些屏蔽系统就认不出来。
- **[Telegram](docs/start/telegram.zh-CN.md)。** 不用服务器，也不用注册其他账号，就能恢复消息连接。
- **[加密 DNS](docs/manual.en.md#open)。** 网络无法读取或伪造您查询的网站地址。
- **[另一个地址](docs/manual.en.md#open)。** 选择另一台服务器，或为自己的调制解调器、移动代理或云服务器获取新地址。
- **[网站为什么打不开](docs/start/site-does-not-open.zh-CN.md)。** 输入网址，应用会用简单的话说明原因，并提供可能有用的按钮。

### Android

- **[手机上也能按一下连接](docs/start/phone-android.zh-CN.md)。** 使用我们的应用，不需要电脑，也不用注册账号。
- **[国家/地区](docs/start/phone-android.zh-CN.md)。** 可以选择速度最快的，也可以自己挑选。
- **[哪些应用使用 VPN](docs/start/phone-android.zh-CN.md)。** 可以让银行应用等不经过 VPN。
- **[自己的代理](docs/start/phone-android.zh-CN.md)。** 粘贴卖家发来的那一行，或扫描二维码。
- **[网站打不开？](docs/start/phone-android.zh-CN.md)** 手机会自动查找原因。
- **[分享给身边的人](docs/start/without-internet.zh-CN.md)。** 即使没有网络，也可以把应用从一部手机传到另一部。

这是新应用，还没有人在真实手机上试用过。

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: the page Countries, bars show how fast each one answers" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: the page My own proxy with the button Check and connect" width="30%"></p>

### iPhone：三种连接方式

- **[不用自己的资源](docs/start/phone-iphone.zh-CN.md)。** 电脑会查找免费服务器，并生成会自动更新的手机连接列表。
- **[不用安装任何应用](docs/start/phone-iphone.zh-CN.md)。** iPhone 和电脑连同一个 Wi-Fi，就能通过电脑上网。
- **[使用自己的代理](docs/start/phone-iphone.zh-CN.md)。** 手机扫描电脑生成的二维码后，就能脱离电脑使用。

这些方式还没有在真实 iPhone 上测试过。

### AI 服务

- **[实际检测](docs/start/ai-services.zh-CN.md)。** ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney 和 Mistral：逐个检查它们是否接受您的地址和所在国家/地区。
- **[寻找可用方式并连接](docs/start/ai-services.zh-CN.md)。** 勾选您需要的服务，应用会寻找一个它们都接受的地址。

### 只能访问获准网站的网络

- **[检查一下](docs/start/allowed-sites-only.zh-CN.md)。** 看看您的网络是不是这种情况。目前应用只知道一个国家获准访问的网站。指南中介绍了手动测试方法。
- **[预先保存](docs/start/allowed-sites-only.zh-CN.md)。** 趁网络还开放，应用可以保存最多 200 台可用服务器，以备无法下载时使用。

没人能保证一定能绕过这种网络限制。能否连接取决于运营商和地区，而且情况每天都可能变化。

### 与他人分享

- **[不用网络也能传送应用](docs/start/without-internet.zh-CN.md)。** 可以用 U 盘、Wi-Fi，或屏幕上的二维码。
- **[用密码保护](docs/start/without-internet.zh-CN.md)。** 可以把可用服务器一起放进一个受保护的文件里带走。
- 用二维码**[连接手机](docs/start/phone-iphone.zh-CN.md)**。

### 代理

- **[免费列表](docs/start/find-free-proxies.zh-CN.md)。** 应用预先启用了 112 个公开列表，您也可以添加自己的列表。
- **[支持各种格式的自有代理](docs/start/own-proxy.zh-CN.md)。** 可以粘贴一行文字、一张表格、服务商发来的消息或一个链接。
- **[通过免费代理连接 VPN](docs/start/free-proxies-vpn.zh-CN.md)。** 只有代理能打开您需要的网站时，应用才会连接。
- **[检查您指定的网站](docs/start/check-my-list.zh-CN.md)。** 应用会实际访问网站，您可以随时重复检查，并设定预期结果。
- 查看每个代理的**[国家/地区、速度和响应时间](docs/speed-test.md)**。
- **[地址是否被隐藏](docs/manual.en.md#check)。** 检查代理会不会把您的地址传给网站。
- **[伪造证书](docs/start/free-proxies-vpn.zh-CN.md)。** 如果代理替换网站证书，应用就会排除它。
- **[失败原因](docs/manual.en.md#check)。** 每次失败都会说明原因：没有响应、密码错误、网站拒绝连接等。
- **[历史记录](docs/manual.en.md#check)。** 保留之前的检查结果，方便了解哪些代理能用得久。
- **[定时检查](docs/schedule-cli.md)。** 应用会按您设定的时间重新检查，也可以在家用服务器上运行。
- **[付费账号](docs/provider-adapters.md)。** 从服务商导入代理列表，再用您指定的网站比较不同服务商。
- **[在家用路由器上也能运行](docs/start/find-free-proxies.zh-CN.md)。** 如果路由器限制新连接，搜索会放慢并自动重试。

<a href="docs/start/find-free-proxies.zh-CN.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="应用找到可用代理，并显示“复制”按钮" width="100%"></a>

### 给程序使用的单一地址

- **[单一地址](docs/start/one-address.zh-CN.md)，**`127.0.0.1:8899`，带用户名和密码，支持 HTTP 和 SOCKS5，并为每个连接分配一个可用代理。
- **[自动切换](docs/exit-rotation.md)**：开启后，在连接失败或每隔几分钟时切换。https:// 网站拒绝连接时，点击 **立即更换**，也可以让脚本发出切换请求。
- **[自己的代理和付费代理](docs/exit-rotation.md)**也会参与切换；付费代理每天有使用上限。
- **[移动代理](docs/exit-rotation.md)。** 应用会访问服务商提供的链接，并等待新地址生效。
- **[保持同一个地址](docs/manual.en.md#gateway)。** 在登录信息中填写会话名称，就能按设定时间使用同一个代理。
- **[分组](docs/group-ports.md)。** 一个端口用于一个国家/地区，另一个端口用于其他用途。
- **[家庭网络](docs/manual.en.md#gateway)。** 其他设备输入密码后，也能使用这个地址。

### 导出

- **[文件](docs/manual.en.md#export)。** 支持 TXT、CSV、JSON、proxychains 列表、PAC 文件，也可以使用自定义格式。
- **[指纹浏览器](docs/antidetect.md)。** 支持 AdsPower、Dolphin Anty、GoLogin、Multilogin、Octo Browser、Undetectable、Incogniton、MoreLogin 和 Kameleo。
- **[Clash 和 sing-box](docs/manual.en.md#export)。** 可直接导入这些客户端的配置文件。
- **[自己的 IPv6 地址段](docs/ipv6-prefix.md)。** 租一台服务器，就能让每个连接使用不同地址的代理。

### 自动化

- **[API](docs/api.md)。** 通过本地 HTTP 启动检查并读取结果。
- **[MCP](docs/mcp-status.md)。** 为 AI 代理提供本地服务。默认只读，您可以允许更多操作。
- **[n8n](docs/n8n.md)。** 社区节点 `n8n-nodes-proxy-workbench`。
- **[Docker](docs/docker.md)。** 在服务器或 NAS 上运行检查、API 和网关。
- **[Browser extension](docs/browser-extension.md)** for Chrome and Firefox. There are ready files for [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) and [Crawlee](docs/crawlee.md) too.
- **[命令行](docs/guide.md)。** 几乎所有功能都能在终端中使用：安装 Python 包后运行 `proxy-workbench --help`；使用 Windows 安装程序时运行 `proxy-workbench-cli --help`。

### 使用体验与隐私

- **支持 12 种语言，**提供深色和浅色主题。
- **[The app updates itself](docs/auto-update.md)** from GitHub and checks the file first. On a Mac the last step is yours, and Android may ask you to confirm. You can turn this off.
- **不用注册账号**，也不统计使用情况。
- **[数据都保存在您这里](docs/privacy.md)。** 链接、设置和结果都存放在电脑上的同一个文件夹中。
- **[换一台电脑继续使用](docs/start/new-computer.md)。** 退出应用，然后自行复制整个数据文件夹。内置备份不会保存您的 VPN 链接、自有服务器和已保存的代理。

### 适合有经验的用户

- **[连接自己的服务器](docs/start/i-have-a-key.zh-CN.md)。** 支持链接和订阅：VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、AnyTLS、WireGuard 和 AmneziaWG。
- **[一次设置新服务器](docs/start/own-server.zh-CN.md)。** 租用一台 Debian 或 Ubuntu 服务器。应用会显示每项更改，然后自动完成设置。
- **[分享您的网络](docs/start/help-relatives.zh-CN.md)。** 身边的人可以通过您的电脑上网；每天的使用时长由您设置。
- **[自己的入口服务器](docs/start/own-entry-server.zh-CN.md)。** 只需七步，付款之前还会先测试地址。
- **[Tor](docs/start/connect.zh-CN.md)。** 电脑上需要安装 Tor Browser。还提供适用于屏蔽 Tor 的网络的网桥。
- **[Cloudflare WARP](docs/start/connect.zh-CN.md)。** 同意 Cloudflare 的条款后，应用会为您获取免费链接。
- **[Psiphon](docs/manual.en.md#open)。** 可配合 Psiphon 命令行客户端和您自行准备的设置文件使用。
- **[其他方法都行不通时](docs/manual.en.md#open)。** 通过 DNS 建立隧道，或使用通话服务器（TURN）。
- **[帮助陌生人连接 Tor](docs/manual.en.md#open)。** 您可以选择时间，让电脑转发加密流量。
- **[告诉大家您的运营商下哪些方式可用](docs/manual.en.md#open)。** 提交前可以先查看报告内容，不含个人信息。

刚开始时不需要这些功能，先试试一键连接。

## 按需求查看指南

不知道从哪里开始？[回答四个问题，就能找到合适的页面](docs/start/choose.zh-CN.md)。

- **打开网站：**[在这台电脑上](docs/start/connect.zh-CN.md) · [在 Android 上](docs/start/phone-android.zh-CN.md) · [在 iPhone 上](docs/start/phone-iphone.zh-CN.md) · [使用自己的代理](docs/start/own-proxy.zh-CN.md) · [AI 服务](docs/start/ai-services.zh-CN.md) · [Telegram](docs/start/telegram.zh-CN.md) · [整台电脑](docs/start/whole-computer.zh-CN.md)
- **代理：**[查找免费代理](docs/start/find-free-proxies.zh-CN.md) · [通过代理连接](docs/start/free-proxies-vpn.zh-CN.md) · [检查列表](docs/start/check-my-list.zh-CN.md) · [给程序使用的单一地址](docs/start/one-address.zh-CN.md) · [脚本、AI 代理和 n8n](docs/start/api-mcp-n8n.zh-CN.md)
- **把应用交给别人：**[不通过互联网](docs/start/without-internet.zh-CN.md)
- **Trouble:** [it does not work](docs/start/it-does-not-work.zh-CN.md) · [a site does not open](docs/start/site-does-not-open.zh-CN.md) · [only a few sites open](docs/start/allowed-sites-only.zh-CN.md) · [move to a new computer](docs/start/new-computer.md) · [remove the app](docs/start/remove-the-app.md)
- **适合有经验的用户：**[自己的服务器](docs/start/i-have-a-key.zh-CN.md) · [新建服务器](docs/start/own-server.zh-CN.md) · [自己的入口服务器](docs/start/own-entry-server.zh-CN.md) · [分享您的网络](docs/start/help-relatives.zh-CN.md)

[用户指南](docs/manual.en.md) · [全部文档](https://davidvoitenko.github.io/proxy-workbench/guides.zh-CN.html) · [网站](https://davidvoitenko.github.io/proxy-workbench/)

## 开始前请了解

- 没有一种方式能在所有网络中使用。应用会尝试几种方式，有时都行不通。
- 项目没有自己的服务器，也不出售任何服务。免费服务器和代理由他人运营：不要用它们输入密码或访问网银。
- VPN 能对网站隐藏您的地址，但服务器的运营者仍然能看到。
- 检查通过，只表示该网站在当时可以访问。
- 不同国家对 VPN 和被屏蔽网站的规定不同。请了解当地规定。
- The Android app was tested in an emulator with Android 10 and 14 and connected on one real phone. Nobody has tried it yet in a network with real blocking.
- 我们用真实的核心程序、Ubuntu 服务器和 Tor 网络测试过 VPN。还没有人在实际的网络屏蔽环境或真实手机上测试过。[测试内容](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## 隐私

不用注册账号，不收集使用分析，也不自动发送崩溃报告。您的链接和结果都保存在电脑上。<br>
您连接的网站、服务器和代理都能看到您的请求。[了解数据存放在哪里](docs/privacy.md)

## 开发者

Python 3.11 及更高版本、本地网页界面和原生 Android 应用。[了解代码结构和测试方法](CONTRIBUTING.zh-CN.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [计划](docs/next.zh-CN.md) · [更新记录](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## 如何参与

Did the app help you? Put a star at the top of this page: that way other people find it too.

告诉我们在您所在的国家/地区，哪些方式能用、哪些不能：[讨论区](https://github.com/DavidVoitenko/proxy-workbench/discussions)，支持任何语言。想贡献代码？请从[适合新手的问题](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)开始，每个问题都列出了涉及的文件和检查方法。操作步骤见 [CONTRIBUTING.md](CONTRIBUTING.zh-CN.md)。

感谢每一位帮助过我们的人：

[![贡献者](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## 许可证

[MIT](LICENSE)。Android 应用使用自己的许可证：[GPL-3.0](native/android-vpn/LICENSE)。
