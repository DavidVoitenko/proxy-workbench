---
layout: guide
lang: zh-CN
title: "一键连接的浏览器扩展程序"
description: "在 Chrome、Edge、Brave、Opera 或 Firefox 中加载扩展程序，只让此浏览器通过已检测的免费代理、自己的代理或本地网关连接。"
entrance: open
order: 3.5
---

# 一键连接的浏览器扩展程序

[English](extension.md)

此扩展程序适用于无法安装软件的电脑。它只更改此浏览器的连接地址，不需要管理员权限。

**要找的按钮：连接**

## 下载压缩包

- 适用于 Chrome、Edge、Brave 和 Opera：[proxy-workbench-extension-chrome.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-chrome.zip)
- 适用于 Firefox 109 或更高版本：[proxy-workbench-extension-firefox.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-firefox.zip)

浏览器商店还没有这个扩展程序，因此请手动加载。您不需要 Python 或其他程序。如果下载没有开始，请从 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension) 获取相同的文件。

## 在 Chrome、Edge、Brave 和 Opera 中安装

1. 将压缩包解压到一个会一直放在原处的文件夹中，例如您的文档文件夹。浏览器会从那里读取扩展程序，因此不要删除或移动这个文件夹。
2. 打开扩展程序页面：`chrome://extensions`、`edge://extensions`、`brave://extensions` 或 `opera://extensions`。
3. 开启 **开发者模式**。
4. 点击 **加载已解压的扩展程序**，然后选择包含 `manifest.json` 的文件夹。
5. 将 Proxy Workbench 固定到浏览器工具栏。

扩展程序不会自动更新。再次下载压缩包，替换同一文件夹中的文件，然后点击扩展程序卡片上的圆形箭头。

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

在弹出窗口中打开 **设置**：

- 选择 **所有网站** 或 **仅限列表中的网站**（有 YouTube、Instagram、X、ChatGPT、Discord 和 Spotify 的快捷按钮，也可以填写自己的域名）。
- **绕过代理**：添加必须直接连接的域名，例如银行网站。`localhost` 和私有 IP 地址范围始终直接连接。

## 注意事项

- **仅限此浏览器。** 扩展程序不会更改整台电脑的网络，也不是系统 VPN。其他程序会直接连接。
- **他人的服务器。** 免费代理由陌生人提供。服务器所有者能看到您访问的网站。请勿通过这些代理输入密码或访问银行网站。
- **仅支持 HTTPS。** 只有 `https://` 和 `wss://` 地址会通过免费代理。普通 `http://` 网页会被拦截，不会以明文发送。
- **WebRTC。** 连接期间，如果浏览器允许，扩展程序会将 `webRTCIPHandlingPolicy` 设为 `disable_non_proxied_udp`。如果浏览器策略阻止此设置，WebRTC 仍可能显示您的真实地址。
- **国家/地区标签。** 纯文本文件 `proxies.txt` 不会为每一行标注国家/地区。如果元数据只列出各国/地区的数量，扩展程序会如实说明。
- **不收集信息。** 扩展程序不会收集或发送任何信息。设置只保存在此浏览器中。

## 如果没有成功

- **开发者模式无法开启。** 这台电脑的管理者禁止了此操作，因此无法在这里加载扩展程序。
- **“未找到可用代理”。** 扩展程序最多检测了 12 个地址，并已关闭代理。请换一个国家/地区，点击 **刷新列表**，或稍后重试。
- **“无法加载代理列表”。** 此网络屏蔽了 GitHub 和其镜像。请使用 **自己的代理** 或 **本地网关**。
- **代理在使用期间失效。** 使用免费代理时，扩展程序会尝试下一个候选地址并更新图标（搜索时显示 `...`，连接成功时显示 `ON`，失败时显示 `X`）。自己的代理和本地网关不会切换到他人的服务器。
- **银行网站或本地网站无法打开。** 将其域名添加到 **绕过代理**，然后点击 **保存**。
- **带密码的自有代理无法连接。** 检查用户名和密码，然后点击 **允许代理登录**。
- **需要让整台电脑通过 VPN 连接。** 请使用桌面版 Proxy Workbench：[一键打开被屏蔽的网站](connect.zh-CN.md)。

## 自行构建

压缩包由 [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) 文件夹生成。如果您想自行构建，请获取源代码，并使用 Python 3.11 或更高版本运行此命令。它会生成相同的文件：

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
