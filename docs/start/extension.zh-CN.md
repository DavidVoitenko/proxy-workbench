---
layout: guide
lang: zh-CN
title: "一键连接的浏览器扩展程序"
description: "在 Chrome、Edge、Brave、Opera 或 Firefox 中加载扩展程序，只让此浏览器通过已检测的免费代理、自己的代理或本地网关连接。"
entrance: open
order: 12
---

# 一键连接的浏览器扩展程序

[English](extension.md)

此扩展程序适用于无法安装软件的电脑。它只更改此浏览器的连接地址，不需要管理员权限。

**要找的按钮：连接**

## 下载压缩包

- 适用于 Chrome、Edge、Brave 和 Opera：[proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- 适用于 Firefox 109 或更高版本：[proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

浏览器商店还没有这个扩展程序，因此请手动加载。您不需要 Python 或其他程序。如果下载没有开始，请从 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension) 获取相同的文件。

## 在 Chrome、Edge、Brave 和 Opera 中安装

1. 将压缩包解压到一个会一直放在原处的文件夹中，例如您的文档文件夹。浏览器会从那里读取扩展程序，因此不要删除或移动这个文件夹。
2. 打开扩展程序页面：`chrome://extensions`、`edge://extensions`、`brave://extensions` 或 `opera://extensions`。
3. 开启 **开发者模式**。
4. 点击 **加载已解压的扩展程序**，然后选择包含 `manifest.json` 的文件夹。
5. 将 Proxy Workbench 固定到浏览器工具栏。

扩展程序不会自动更新。再次下载压缩包，替换同一文件夹中的文件，然后点击扩展程序卡片上的圆形箭头。

### 其他桌面浏览器

| 浏览器 | 需要什么 |
| --- | --- |
| Edge | Chrome 压缩包，在 `edge://extensions` 开启开发者模式。 |
| Opera | Chrome 压缩包，`opera://extensions`。请检查是否允许访问所需网站。内置 VPN 或代理工具可能会阻止代理控制。 |
| Brave | Chrome 压缩包，`brave://extensions`。请检查哪个扩展程序在控制代理。 |
| Yandex 浏览器 | 如果支持从文件夹加载，可在 `browser://extensions` 尝试 Chrome 压缩包。 |
| Vivaldi | Chrome 压缩包，`vivaldi://extensions`。 |
| Safari | 两个压缩包都不适用。Safari 需要采用不同网络控制方式并经过 Apple 签名的独立版本。 |

Chrome 内核浏览器需要支持 Manifest V3 并允许控制代理。密码登录需要 Chrome 108 或支持 `webRequestAuthProvider` 的兼容浏览器。如果浏览器或管理员设置阻止了这些功能，请保持原有保护开启。

## 在 Firefox 中安装

1. 将压缩包解压到一个文件夹中。
2. 打开 `about:debugging#/runtime/this-firefox`。
3. 点击 **临时加载附加组件**，然后从该文件夹中选择 `manifest.json`。

Firefox 只会保留以这种方式加载的附加组件，直到您关闭浏览器。每次启动后都要再次加载 `manifest.json`。在扩展程序上架之前，都会如此。

## 使用方法

1. 点击扩展程序图标并选择来源：
   - **免费且已检测**：本项目的 GitHub Actions 每三小时检测一次的 HTTP 和 SOCKS5 代理列表，并带有备用镜像。
   - **自己的代理**：主机、端口，以及可选的用户名和密码。代理需要登录时，点击 **允许代理登录**。
   - **本地网关**：在这台电脑上运行的 Proxy Workbench（默认地址为 `127.0.0.1:8899`）。
2. 使用免费代理时，选择 **国家/地区**（初始选项为 **最快**），然后点击 **连接**。
3. 首次使用免费代理前，扩展程序会显示警告。请阅读后点击 **了解并连接**。
4. 扩展程序会按顺序检测候选地址，最多检测 12 个，每个地址限时 6 秒，并显示进度：**正在检测代理 3/12**。
5. 图标显示 **ON** 后，打开网站。使用完毕后，点击 **断开连接**。

## 哪些网站通过代理连接

默认选择 **所有网站**。`localhost`、私有地址以及 **绕过代理** 中的条目会直接连接。域名规则同时包含子域名。

**选择单个网站、列表或标签页后，其他流量会直接连接，不受此代理保护。** 图片和视频可能来自其他域名。连接检查仍会经过代理。在 Chrome 中，这包括所有发往 `www.gstatic.com` 的 HTTPS 请求，因为浏览器隐藏了页面路径。

1. 打开普通网页并点击扩展程序图标。选择 **仅此网站**，即可在所有标签页中让当前显示的域名通过代理。在 Chrome 中，`activeTab` 权限让扩展程序在打开弹出窗口时读取当前页面地址。
2. 在 Firefox 中，**仅此标签页** 会跟随该标签页内的跳转。其他标签页和没有标签页 ID 的请求会直接连接。
3. 确认选择后，点击 **连接** 并刷新页面。连接前再次点击已选项可取消选择。**断开连接** 会恢复浏览器原来的设置。关闭选中的标签页也会断开代理。
4. 如需使用保存的列表，请打开 **设置 → 仅限列表中的网站**。选择 **视频**、**人工智能**、**社交媒体** 或单个服务。每行添加一个自己的域名，然后点击 **保存**。更改会在下次连接时生效。要恢复正常，请选择 **所有网站** 并检查例外项。

## 从 SwitchyOmega 或 ZeroOmega 迁移规则

1. 在旧扩展程序中选择“Import/Export -> Make backup”。请妥善保管该文件，不要公开。
2. 在 Proxy Workbench 中选择 **设置 → 导入规则**，然后选择 `.bak` 文件（schema 2 JSON）或 UTF-8/Base64 格式的 AutoProxy 列表。限制为 1 MiB、256 个配置，以及包含现有列表在内的 4096 条规则。
3. 检查建议的模式、代理域名和例外项。被跳过的条目会显示行号，或类似 `#2/3` 的配置和规则编号。支持简单域名，包括 `*.example.org`、`||example.org^` 以及类似 `@@||example.org^` 的例外规则。来自不同配置的域名都会使用当前选中的同一个代理。路径、复杂模式、服务器、密码、订阅和脚本不会被导入。
4. 点击 **添加到列表**，检查各字段后点击 **保存**。添加代理域名会选择 **仅限列表中的网站**。现有条目会保留。在预览中点击 **取消** 不会做任何更改。保存后，删掉新增的行并恢复旧模式即可撤销更改。

## 在 Omega 中使用 Workbench 代理

请先备份 Omega。在桌面应用中查看正在运行的 HTTP 网关的地址和端口。在 SwitchyOmega 或 ZeroOmega 中创建一个“Proxy”配置，填入 HTTP、`127.0.0.1` 和该端口，应用更改并选择该配置。同一时间只应有一个扩展程序控制代理。

对于 ZeroOmega，您可以在“网关 -> 开发者工具 -> ZeroOmega”下[下载网关配置](../gateway/omega-profile.md#download-from-desktop)。选择保留现有设置，检查更改，然后通过“Import/Export -> Restore from file”加载新文件。恢复会替换现有设置。如需回退，请恢复原始备份并选择之前的配置。

## Chrome 中的代理密码

在 **自己的代理** 下选择 HTTP，输入主机、端口、用户名和密码。点击 **允许代理登录**。所有网站的访问权限允许浏览器报告任何目标地址的代理登录请求。扩展程序只会针对所选的代理主机和端口响应，且每个请求只响应一次。如果被拒绝，请检查填写的信息。Chrome 不支持对 SOCKS5 使用这种登录方式。

浏览器配置会保存这些信息。如果想把密码留在桌面应用中，请使用 **本地网关**，并通过不需要密码的本地私有端口连接。请勿将该端口对其他设备开放。

## 网站能看到什么

打开 **网站能看到什么** 可查看浏览器的时区和语言，扩展程序不会更改它们。**检查 IP 和 WebRTC** 会联系 `api64.ipify.org`。该服务会看到扩展程序页面请求的 IP。在网站、列表或标签页模式下，此请求可能会直接连接，因此所选页面可能会显示不同的地址。

WebRTC 检查会在不连接外部服务器的情况下查找本地地址。浏览器可能会显示 `.local` 名称或隐藏地址。结果为空并不代表一定安全。**连接时限制 WebRTC** 会控制所有标签页的浏览器设置。取消勾选即可移除扩展程序的限制。

## 注意事项

- **仅限此浏览器。** 扩展程序不会更改整台电脑的网络，也不是系统 VPN。其他程序会直接连接。
- **他人的服务器。** 免费代理由陌生人提供。服务器所有者能看到您访问的网站。请勿通过这些代理输入密码或访问银行网站。
- **仅支持 HTTPS。** 只有 `https://` 和 `wss://` 地址会通过免费代理。所选网站上的普通 `http://` 页面会被拦截。
- **WebRTC。** 勾选复选框后，如果浏览器允许，扩展程序会将 `webRTCIPHandlingPolicy` 设为 `disable_non_proxied_udp`。如果浏览器策略阻止此设置，WebRTC 仍可能显示您的真实地址。
- **国家/地区标签。** 纯文本文件 `proxies.txt` 不会为每一行标注国家/地区。如果元数据只列出各国/地区的数量，扩展程序会如实说明。
- **本地存储。** 设置和规则保存在浏览器中。列表和检查会使用外部服务。

## 如果没有成功

- **开发者模式无法开启。** 这台电脑的管理者禁止了此操作，因此无法在这里加载扩展程序。
- **“未找到可用代理”。** 扩展程序最多检测了 12 个地址，并已关闭代理。请换一个国家/地区，点击 **刷新列表**，或稍后重试。
- **“无法加载代理列表”。** 此网络屏蔽了 GitHub 和其镜像。请使用 **自己的代理** 或 **本地网关**。
- **代理在使用期间失效。** 使用免费代理时，扩展程序会尝试下一个候选地址并更新图标（搜索时显示 `...`，连接成功时显示 `ON`，失败时显示 `X`）。自己的代理和本地网关不会切换到他人的服务器。
- **银行网站或本地网站无法打开。** 将其域名添加到 **绕过代理**，然后点击 **保存**。
- **带密码的自有代理无法连接。** 检查用户名和密码，然后点击 **允许代理登录**。
- **需要让整台电脑通过 VPN 连接。** 请使用桌面版 Proxy Workbench：[一键打开被屏蔽的网站](connect.zh-CN.md)。

## 自行构建

压缩包由 [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) 文件夹生成。如果您想自行构建，请获取源代码，并使用 Python 3.11 或更高版本运行此命令。如果压缩包中还没有新按钮，请从当前源代码构建：

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
