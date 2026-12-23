<!-- Generated. Edit packaging/readme/zh-CN.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <b>简体中文</b></sub>

<img src="docs/assets/icon.png" alt="" width="88">

# Proxy Workbench

### 一个应用，免费 VPN 和免费代理。<br>按一下就能用，不用注册。

**Free VPN.** Press one button, and the app looks for a way to open blocked sites. On a computer and on Android.

**Free proxies.** HTTP and SOCKS addresses for programs, scripts and tests. On a computer.

**Free search and check.** Only the proxies that open your site stay. On a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=%E7%89%88%E6%9C%AC&amp;color=0f9d6b" alt="版本" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=%E4%B8%8B%E8%BD%BD%E9%87%8F&amp;color=0f9d6b" alt="下载量" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=%E8%AE%B8%E5%8F%AF%E8%AF%81&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="许可证" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/readme/connected-dark.zh-CN.webp"><img src="docs/assets/screenshots/readme/connected-light.zh-CN.webp" alt="“互联网”页面显示已连接、所在国家和醒目的圆形按钮" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.zh-CN.html"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/readme/quick-start-found-dark.zh-CN.webp"><img src="docs/assets/screenshots/readme/quick-start-found-light.zh-CN.webp" alt="应用找到可用代理，并显示“复制”按钮" width="410"></picture></a>

<sub>Pages of the app with example data. Country and speed are different each time.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="docs/assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="docs/assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="docs/assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="docs/assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html"><img src="docs/assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file). An iPhone connects with the help of a computer.</sub>

**[All files](#download)** · **[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=zh-CN)** · [Free VPN](#free-vpn) · [Free proxies](#free-proxies) · [Is it safe?](#know) · [Guides](#guides)

</div>

> **Why is it free?** The project has no servers of its own and sells nothing. The app uses open servers and proxies of other people. Do not type passwords or open your bank through them. Open source, no usage statistics. [Who sees what](#who-sees-what)

<a id="free-vpn"></a>

## Free VPN: open blocked sites

电脑和手机都能用的免费 VPN。

1. 打开应用，选择 <b>互联网</b>。
2. 按 <b>连接</b>。应用会先征求一次同意，之后才能使用免费服务器。
3. 等到出现 <b>您已连接</b> 或 <b>已开启，不经过服务器</b>，然后打开网站。

**[连接步骤说明 →](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)**

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html"><img src="docs/assets/screenshots/readme/android-on.webp" alt="手机上的 Workbench VPN：已连接，显示国家和速度" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html"><img src="docs/assets/screenshots/readme/android-countries.webp" alt="Workbench VPN 的“国家/地区”页面：进度条显示各地的响应速度" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html"><img src="docs/assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN 的“自己的代理”页面，带有“检查并连接”按钮" width="31%"></a><br><sub>Example data.</sub></p>

| 可以做什么 | <sub>在电脑上</sub> | <sub>在 Android 手机上</sub> |
| --- | :---: | :---: |
| 按一下按钮打开被屏蔽的网站 | ✓ | ✓ |
| 选择国家/地区 | ✓ | ✓ |
| 检测速度、地址是否干净，以及是否有流量绕过 VPN | ✓ | ✓ |
| 通过自己的代理连接 | ✓ | ✓ |
| 寻找 AI 服务接受的连接方式 | ✓ | ✓ |
| 查明网站为什么打不开 | ✓ | ✓ |
| 让银行网站不经过 VPN | ✓ | ✓ |
| 为只能访问获准网站的网络预存服务器 | ✓ | ✓ |
| 不用互联网也能把应用传给别人 | ✓ | ✓ |
| 重启后重新连接 | ✓ | ✓ |
| 不经过服务器，恢复 Telegram | ✓ | – |
| 让指定程序不经过 VPN | ✓ | – |

<details>
<summary><b>电脑上的 VPN</b> · 18</summary>

- <b>[按一下按钮](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)。</b> 应用会自动寻找可用方式：不经过服务器、通过免费服务器，或通过检测过的免费代理。
- **[Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>.** The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- **[Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>.** One button shows the speed, how sites see the address and whether anything goes past the VPN.
- <b>[自己的代理](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.zh-CN.html)。</b> 粘贴卖家发来的那一行，再点击 <b>检查并连接</b>。
- <b>[服务器失效时](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)，</b>应用会自动切换到下一个可用的服务器。
- <b>[整台电脑或仅浏览器](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.zh-CN.html)。</b> 您可以选择哪些程序使用 VPN。
- <b>[哪些网站走 VPN](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.zh-CN.html)。</b> 可以全部使用、只让列表中的网站使用，也可以让除列表外的网站使用，例如网银。
- **Programs without the VPN.** Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- <b>[必须能打开的网站](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)。</b> 最多填写 8 个网站。应用只会通过能打开所有这些网站的方式连接。
- <b>[始终隐藏我的地址](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)。</b> 开启后，应用会跳过不经过服务器的方式。如果没有打开 <b>整台电脑</b>，浏览器里的通话和部分程序仍可能绕过 VPN。
- <b>[断线时保持离线](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.zh-CN.html)。</b> 默认关闭。开启后，浏览器中的网站会等待 VPN 恢复，不会绕过 VPN 打开。要让所有程序都这样，请同时开启 <b>整台电脑</b>。
- <b>[重启后自动连接](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)</b>：勾选 <b>电脑启动时自动连接</b>。如果开启了 <b>整台电脑</b>，请自行点击 <b>连接</b>；系统每次都会要求您授权。
- Mac 上可以使用<b>[时钟旁的菜单](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)</b>。在 Windows 上，请先开启 <b>高级模式</b>，再依次选择 <b>使用说明 → 后台层 → 显示系统托盘图标</b>，然后点击 <b>应用</b>。
- <b>[不用服务器打开网站](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.zh-CN.html)。</b> 应用会把网站名称拆成几段发送，有些屏蔽系统就认不出来。
- <b>[Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.zh-CN.html)。</b> 不用服务器，也不用注册其他账号，就能恢复消息连接。
- <b>[加密 DNS](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 网络无法读取或伪造您查询的网站地址。
- <b>[另一个地址](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 选择另一台服务器，或为自己的调制解调器、移动代理或云服务器获取新地址。
- <b>[网站为什么打不开](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.zh-CN.html)。</b> 输入网址，应用会用简单的话说明原因，并提供可能有用的按钮。

</details>

<details>
<summary><b>Android</b> · 8</summary>

- <b>[手机上也能按一下连接](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html)。</b> 使用我们的应用，不需要电脑，也不用注册账号。
- **[Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>.** The fastest one or any country of the free lists.
- **[Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>.** Speed, a clean address and leaks.
- **[AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.zh-CN.html).** The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- <b>[哪些应用使用 VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html)。</b> 可以让银行应用等不经过 VPN。
- <b>[自己的代理](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html)。</b> 粘贴卖家发来的那一行，或扫描二维码。
- <b>[网站打不开？](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html)</b> 手机会自动查找原因。
- <b>[分享给身边的人](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.zh-CN.html)。</b> 即使没有网络，也可以把应用从一部手机传到另一部。

Android 应用已在 Android 10 和 14 模拟器中测试，也曾在一部真实手机上成功连接。但还没有人在有实际网络屏蔽的环境中试过。

</details>

<details>
<summary><b>iPhone：三种连接方式</b> · 3</summary>

- <b>[不用自己的资源](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html)。</b> 电脑会查找免费服务器，并生成会自动更新的手机连接列表。
- <b>[不用安装任何应用](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html)。</b> iPhone 和电脑连同一个 Wi-Fi，就能通过电脑上网。
- <b>[使用自己的代理](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html)。</b> 手机扫描电脑生成的二维码后，就能脱离电脑使用。

这些方式还没有在真实 iPhone 上测试过。

</details>

<details>
<summary><b>AI 服务</b> · 2</summary>

- <b>[实际检测](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.zh-CN.html)。</b> ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney 和 Mistral：逐个检查它们是否接受您的地址和所在国家/地区。
- <b>[寻找可用方式并连接](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.zh-CN.html)。</b> 勾选您需要的服务，应用会寻找一个它们都接受的地址。

</details>

<details>
<summary><b>只能访问获准网站的网络</b> · 2</summary>

- <b>[检查一下](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.zh-CN.html)。</b> 看看您的网络是不是这种情况。目前应用只知道一个国家获准访问的网站。指南中介绍了手动测试方法。
- <b>[预先保存](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.zh-CN.html)。</b> 趁网络还开放，应用可以保存最多 200 台可用服务器，以备无法下载时使用。

没人能保证一定能绕过这种网络限制。能否连接取决于运营商和地区，而且情况每天都可能变化。

</details>

<details>
<summary><b>与他人分享</b> · 3</summary>

- <b>[不用网络也能传送应用](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.zh-CN.html)。</b> 可以用 U 盘、Wi-Fi，或屏幕上的二维码。
- <b>[用密码保护](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.zh-CN.html)。</b> 可以把可用服务器一起放进一个受保护的文件里带走。
- 用二维码<b>[连接手机](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html)</b>。

</details>

<b>打开网站：</b>[在这台电脑上](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html) · [在 Android 上](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html) · [在 iPhone 上](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html) · [使用自己的代理](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.zh-CN.html) · [AI 服务](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.zh-CN.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.zh-CN.html) · [整台电脑](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.zh-CN.html)

<a id="free-proxies"></a>

## Free proxies: find, check, use

免费代理地址，可用于测试、脚本和程序。

1. 选择 <b>检测</b>，输入一个可以检测的网站；也可以留空。
2. 按 <b>查找</b>。应用只会留下确实能打开该网站的代理。
3. 按 <b>复制</b>，或者把一个会自动切换代理的地址交给您的程序。

**[查找代理步骤说明 →](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.zh-CN.html)**

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.zh-CN.html"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/readme/proxies-dark.zh-CN.webp"><img src="docs/assets/screenshots/readme/proxies-light.zh-CN.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

### Why not just take a list from GitHub?

The proxies are the same: the app reads such lists too. The difference is the check.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

### What you learn about every proxy

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

**What it can do, on a computer:**

- 查找免费代理，并在您指定的网站上检测
- Check them on your own site
- Check your own list: site, country, reason
- 卸载应用前恢复所有设置
- 给程序用一个地址，背后自动更换代理
- 每隔几分钟更换自有代理的地址
- 为每个浏览器配置文件使用单独的地址
- Save as TXT, CSV, JSON, PAC, Clash or sing-box
- API、MCP、n8n 和 Docker

### For your script

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.zh-CN.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.zh-CN.html)

<details>
<summary><b>代理</b> · 15</summary>

- **[Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.zh-CN.html).** **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- <b>[支持各种格式的自有代理](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.zh-CN.html)。</b> 可以粘贴一行文字、一张表格、服务商发来的消息或一个链接。
- **[Many proxies of your own](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.zh-CN.html).** Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- <b>[通过免费代理连接 VPN](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.zh-CN.html)。</b> 只有代理能打开您需要的网站时，应用才会连接。
- <b>[检查您指定的网站](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.zh-CN.html)。</b> 应用会实际访问网站，您可以随时重复检查，并设定预期结果。
- **[Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>** of every proxy that works, with each search.
- **[Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>** after one free download of the country database on the page **Sources**.
- **[Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>** with the button **Check speed and cleanliness**.
- <b>[地址是否被隐藏](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。</b> 检查代理会不会把您的地址传给网站。
- <b>[伪造证书](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.zh-CN.html)。</b> 如果检测到代理替换了受检网站的证书，应用就会排除它。
- <b>[失败原因](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。</b> 每次失败都会说明原因：没有响应、密码错误、网站拒绝连接等。
- <b>[历史记录](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。</b> 保留之前的检查结果，方便了解哪些代理能用得久。
- <b>[定时检查](docs/schedule-cli.md)<sup>EN</sup>。</b> 应用会按您设定的时间重新检查，也可以在家用服务器上运行。
- <b>[付费账号](docs/provider-adapters.md)<sup>EN</sup>。</b> 从服务商导入代理列表，再用您指定的网站比较不同服务商。
- <b>[在家用路由器上也能运行](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.zh-CN.html)。</b> 如果路由器限制新连接，搜索会放慢并自动重试。

</details>

<details>
<summary><b>给程序使用的单一地址</b> · 7</summary>

- <b>[单一地址](https://davidvoitenko.github.io/proxy-workbench/start/one-address.zh-CN.html)，</b>`127.0.0.1:8899`，带用户名和密码，支持 HTTP 和 SOCKS5，并为每个连接分配一个可用代理。
- <b>[自动切换](docs/exit-rotation.md)<sup>EN</sup></b>：开启后，在连接失败或每隔几分钟时切换。https:// 网站拒绝连接时，点击 <b>立即更换</b>，也可以让脚本发出切换请求。
- <b>[自己的代理和付费代理](docs/exit-rotation.md)<sup>EN</sup></b>也会参与切换；付费代理每天有使用上限。
- <b>[移动代理](docs/exit-rotation.md)<sup>EN</sup>。</b> 应用会访问服务商提供的链接，并等待新地址生效。
- <b>[保持同一个地址](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>。</b> 在登录信息中填写会话名称，就能按设定时间使用同一个代理。
- <b>[分组](docs/group-ports.md)<sup>EN</sup>。</b> 一个端口用于一个国家/地区，另一个端口用于其他用途。
- <b>[家庭网络](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>。</b> 其他设备输入密码后，也能使用这个地址。

</details>

<details>
<summary><b>导出</b> · 4</summary>

- <b>[文件](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>。</b> 支持 TXT、CSV、JSON、proxychains 列表、PAC 文件，也可以使用自定义格式。
- <b>[指纹浏览器](docs/antidetect.md)<sup>EN</sup>。</b> 支持 AdsPower、Dolphin Anty、GoLogin、Multilogin、Octo Browser、Undetectable、Incogniton、MoreLogin 和 Kameleo。
- <b>[Clash 和 sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>。</b> 可直接导入这些客户端的配置文件。
- <b>[自己的 IPv6 地址段](docs/ipv6-prefix.md)<sup>EN</sup>。</b> 租一台服务器，就能让每个连接使用不同地址的代理。

</details>

<details>
<summary><b>自动化</b> · 7</summary>

- <b>[API](docs/api.md)<sup>EN</sup>。</b> 通过本地 HTTP 启动检查并读取结果。
- <b>[MCP](docs/mcp-status.md)<sup>EN</sup>。</b> 为 AI 代理提供本地服务。默认只读，您可以允许更多操作。
- <b>[n8n](docs/n8n.md)<sup>EN</sup>。</b> 社区节点 `n8n-nodes-proxy-workbench`。
- **[GitHub Action](docs/github-action.md)<sup>EN</sup>.** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- <b>[Docker](docs/docker.md)<sup>EN</sup>。</b> 在服务器或 NAS 上运行检查、API 和网关。
- 适用于 Chrome 和 Firefox 的<b>[浏览器扩展](docs/browser-extension.md)<sup>EN</sup></b>。也提供 [Home Assistant](docs/home-assistant.md)<sup>EN</sup>、[Grafana](docs/group-metrics.md)<sup>EN</sup> 和 [Crawlee](docs/crawlee.md)<sup>EN</sup> 的现成文件。
- <b>[命令行](docs/guide.md)<sup>EN</sup>。</b> 几乎所有功能都能在终端中使用：安装 Python 包后运行 `proxy-workbench --help`；使用 Windows 安装程序时运行 `proxy-workbench-cli --help`。

</details>

<b>代理：</b>[查找免费代理](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.zh-CN.html) · [通过代理连接](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.zh-CN.html) · [检查列表](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.zh-CN.html) · [给程序使用的单一地址](https://davidvoitenko.github.io/proxy-workbench/start/one-address.zh-CN.html) · [脚本、AI 代理和 n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.zh-CN.html)

<a id="download"></a>

## 下载 4.0.0

选您那一行里的第一个文件。Windows 和 Mac 不用再安装其他东西。 At the first connection the app on a computer also downloads [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program of the MetaCubeX authors that carries the VPN: about 20 MB, from GitHub or a copy at SourceForge. It accepts only the exact file whose checksum is written in our code.

<a id="check-the-file"></a>

<details>
<summary>Windows 或 macOS 提示文件有风险？了解如何检查并打开</summary>

Mac 和 Windows 版 4.0.0 没有发布者签名，因此系统会发出警告。 先确认文件没有被替换：由 64 个字符组成的 SHA-256 校验和，必须与 [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) 中对应的一行一致。 如果找不到校验和，或者校验和不一致，<b>不要打开文件</b>。 校验和一致，并不能证实发布者的身份。

把 `FILE` 换成文件名：

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

Somebody sent you the file in a chat? Take it from this page instead, or compare the checksum first. For experienced people: GitHub keeps a record that each file was built from this code. `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench` checks it.

[系统发出警告时该怎么做：分步说明](docs/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. 您用的是哪款 Mac？点击 Apple 菜单中的 <b>关于本机</b>，就能看到芯片或处理器型号。 准备更新？请先[备份数据](docs/storage.md#move-to-another-computer)<sup>EN</sup>：退出应用，然后自行复制整个数据文件夹。内置备份不会保存您的 VPN 链接、自有服务器和已保存的代理。

</details>

| 系统 | 下载 |
| --- | --- |
| <b>Android</b> 10 或更高版本（ARM64，适用于大多数手机） | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.zh-CN.html) |
| <b>iPhone</b> | [三种连接方式，不用安装我们的应用](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.zh-CN.html) |
| <b>Windows</b>（x64，几乎所有电脑） | [安装程序](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [便携版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| <b>Mac</b>，Apple 芯片（M1 及更新型号） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| <b>Mac</b>，Intel 处理器 | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| <b>Linux</b> | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| 任何安装了 Python 3.11 或更高版本的系统 | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [安装说明](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[全部下载](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [源代码](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

**Did the app help you?** Press ☆ at the top of the [project page](https://github.com/DavidVoitenko/proxy-workbench): that is how other people find it. Everybody can see who pressed it. The app works the same without it.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/buttons/star.svg" height="44" alt="Star"></a>

有人打不开 GitHub？[不用互联网也能把应用传给对方](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.zh-CN.html)。

<a id="who-sees-what"></a>

## 免费使用，或连接自己的代理或服务器

无论怎么用，应用都是免费的。先试试一键连接。如果您想要一个固定地址，可以使用自己买的代理。买了 VPN？那就使用该 VPN 自带的应用。

- **免费服务器（由他人运营）.** 免费. 浏览网站、看新闻和视频。不适合输入密码或使用网银. [按一下按钮](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)
- **自己的代理.** 按服务商的价格. 日常使用、固定地址或选择特定国家. [粘贴卖家发来的那一行](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.zh-CN.html)
- **自己的服务器，适合有经验的用户.** 向主机服务商租一台小服务器的费用. 日常使用、收发邮件和工作，也可以与家人共用. [让应用帮您设置](https://davidvoitenko.github.io/proxy-workbench/start/own-server.zh-CN.html)

| You use | 谁能看到您打开了哪些网站 | Do sites see your address? |
| --- | --- | --- |
| **免费服务器（由他人运营）** | 运营服务器的人。使用免费代理或不经过服务器时，您的网络服务提供商也能看到 | No. Without a server: yes |
| **自己的代理** | 卖家和您的网络服务提供商 | No |
| **自己的服务器，适合有经验的用户** | 主机服务商能看到网站地址，也知道是谁付费 | No |

<a id="know"></a>

## 开始前请了解

- **Your address is not always hidden.** The app may find a way without a server. If the screen says **On, without a server**, sites see your real address and your provider sees which sites you open. To rule this out, tick [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html). With a server, sites see its address, but its owner sees yours.
- 没有一种方式能在所有网络中使用。应用会尝试几种方式，有时都行不通。
- 项目没有自己的服务器，也不出售任何服务。免费服务器和代理由他人运营：不要用它们输入密码或访问网银。
- The owner of a free server or proxy can read and change pages without HTTPS.
- 检查通过，只表示该网站在当时可以访问。
- 不同国家对 VPN 和被屏蔽网站的规定不同。请了解当地规定。
- Android 应用已在 Android 10 和 14 模拟器中测试，也曾在一部真实手机上成功连接。但还没有人在有实际网络屏蔽的环境中试过。
- The VPN on the computer was tested with a real core, a real Ubuntu server and the real Tor network, but not in a network with real blocking either.

不用注册账号，不收集使用分析，也不自动发送崩溃报告。您的链接和结果都保存在电脑上。 您连接的网站、服务器和代理都能看到您的请求。[了解数据存放在哪里](docs/privacy.md)<sup>EN</sup>

### How to check us

- GitHub builds the files from this source code and signs a record of it. Check your file: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- **Closed networks in a laboratory, not in a real network.** A Linux machine filters the line as such networks do, and both apps have only their one button. Behind three kinds of filters the phone got out in about 2 seconds, and in about 12 where only approved sites open, as long as its reserve held a living server at an approved address. When everything but a few sites is closed for you, nobody gets out. [How it is built and what it does not prove](https://github.com/DavidVoitenko/proxy-workbench/blob/main/packaging/closed_networks/README.md)
- [What was tested and what was not (in Russian)](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel). Nobody from outside has audited the app yet.
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## 使用体验与隐私

- <b>支持 12 种语言，</b>提供深色和浅色主题。
- **All tools on one page,** with a search for what you want to do.
- <b>[应用会自动更新](docs/auto-update.md)<sup>EN</sup></b>，从 GitHub 下载后会先检查文件。Mac 上最后一步由您确认，Android 也可能要求确认。您可以关闭自动更新。
- <b>不用注册账号</b>，也不统计使用情况。
- <b>[链接和结果都保存在您的电脑上](docs/privacy.md)<sup>EN</sup>，</b>与设置一起放在同一个文件夹中。
- <b>[换一台电脑继续使用](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.zh-CN.html)。</b> 退出应用，然后自行复制整个数据文件夹。内置备份不会保存您的 VPN 链接、自有服务器和已保存的代理。

<details>
<summary><b>适合有经验的用户</b> · 10</summary>

- <b>[连接自己的服务器](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.zh-CN.html)。</b> 支持链接和订阅：VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、AnyTLS、WireGuard 和 AmneziaWG。
- <b>[一次设置新服务器](https://davidvoitenko.github.io/proxy-workbench/start/own-server.zh-CN.html)。</b> 租用一台 Debian 或 Ubuntu 服务器。应用会显示每项更改，然后自动完成设置。
- <b>[分享您的网络](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.zh-CN.html)。</b> 身边的人可以通过您的电脑上网；每天的使用时长由您设置。
- <b>[自己的入口服务器](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.zh-CN.html)。</b> 只需七步，付款之前还会先测试地址。
- <b>[Tor](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)。</b> 电脑上需要安装 Tor Browser。还提供适用于屏蔽 Tor 的网络的网桥。
- <b>[Cloudflare WARP](https://davidvoitenko.github.io/proxy-workbench/start/connect.zh-CN.html)。</b> 同意 Cloudflare 的条款后，应用会为您获取免费链接。
- <b>[Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 可配合 Psiphon 命令行客户端和您自行准备的设置文件使用。
- <b>[其他方法都行不通时](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 通过 DNS 建立隧道，或使用通话服务器（TURN）。
- <b>[帮助陌生人连接 Tor](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 您可以选择时间，让电脑转发加密流量。
- <b>[告诉大家您的运营商下哪些方式可用](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 提交前可以先查看报告内容，不含个人信息。

刚开始时不需要这些功能，先试试一键连接。

</details>

[All functions on one page of the website](https://davidvoitenko.github.io/proxy-workbench/features.zh-CN.html)

<a id="guides"></a>

## 按需求查看指南

不知道从哪里开始？[回答四个问题，就能找到合适的页面](https://davidvoitenko.github.io/proxy-workbench/start/choose.zh-CN.html)。

Pages marked EN are in English.

- <b>把应用交给别人：</b>[不通过互联网](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.zh-CN.html)
- <b>遇到问题：</b>[应用无法使用](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.zh-CN.html) · [网站打不开](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.zh-CN.html) · [只能打开少数网站](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.zh-CN.html) · [换到新电脑](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.zh-CN.html) · [卸载应用](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.zh-CN.html)
- <b>适合有经验的用户：</b>[自己的服务器](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.zh-CN.html) · [新建服务器](https://davidvoitenko.github.io/proxy-workbench/start/own-server.zh-CN.html) · [自己的入口服务器](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.zh-CN.html) · [分享您的网络](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.zh-CN.html)

[用户指南](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [全部文档](https://davidvoitenko.github.io/proxy-workbench/guides.zh-CN.html) · [网站](https://davidvoitenko.github.io/proxy-workbench/index.zh-CN.html)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/index.zh-CN.html) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

告诉我们在您所在的国家/地区，哪些方式能用、哪些不能：[讨论区](https://github.com/DavidVoitenko/proxy-workbench/discussions)，支持任何语言。想贡献代码？请从[适合新手的问题](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)开始，每个问题都列出了涉及的文件和检查方法。操作步骤见 [CONTRIBUTING.md](CONTRIBUTING.zh-CN.md)。

感谢每一位帮助过我们的人：

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## 开发者

The app is a service in Python on your own computer with a web page. It keeps its data in SQLite and starts Mihomo for the VPN. The Android app is separate: Java with an engine in Go that contains Mihomo.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 及更高版本、本地网页界面和原生 Android 应用。[了解代码结构和测试方法](CONTRIBUTING.zh-CN.md) · [API](docs/api.md)<sup>EN</sup> · [MCP](docs/mcp-status.md)<sup>EN</sup> · [计划](docs/next.zh-CN.md) · [更新记录](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="license"></a>

## 许可证

[MIT](LICENSE)。Android 应用使用自己的许可证：[GPL-3.0](native/android-vpn/LICENSE)。
