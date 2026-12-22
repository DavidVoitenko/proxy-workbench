---
layout: manual
lang: zh-CN
title: "开始使用 Proxy Workbench"
description: "安装应用、检查第一份列表、连接本地网关并导出可用代理的中文简明指南。"
back_to_top: "返回顶部"
all_guides: "所有指南"
---

# 开始使用 Proxy Workbench

*简体中文 · [完整英文手册](manual.en.md)。本文是简版。如内容有出入，以英文版为准。*

[安装](#install) · [首次检查](#check) · [网关](#gateway) · [导出](#export) · [故障排查](#help)

<a id="install"></a>

## 安装 Proxy Workbench

> **这些安装程序未签名。** 请将 SHA-256 与同一文件的可信值进行比对。如果不一致或无法获取可信值，请勿打开该文件。[下载警告](download-warnings.zh-CN.md)。校验和不能验证发布者身份。

- **配备 M 系列芯片的 Mac (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [安装程序](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [便携版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [完整源码归档](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

安装前请备份工作区。在 Windows 11 ARM64 上，登录时托盘图标可能不显示，此时请按 **Alt+Tab** 选择 Proxy Workbench 窗口，或重新启动应用。

**安装 wheel。** 验证 SHA-256 后，激活 Python 3.11+ 虚拟环境，然后在下载文件夹中运行以下命令。

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

在 Linux 或其他装有 Python 3.11+、Git 和 pipx 的计算机上，请安装带标签的源码版本并启动桌面应用。

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

如果安装后找不到可执行文件，请运行 `pipx ensurepath`，然后打开新的终端。如果已检出源码，请使用 `Start.bat`、`Start.command` 或 `./run.sh`。

<a id="check"></a>

## 首次检查

1. 使用您自己掌控的列表。在 **来源** 中添加一个不带密码的地址。对于带凭据的账户，请在[检出的源码版本](personal.md)中使用 **我的代理**。
2. 在 **扫描** 中选择一个您有权检查的 HTTPS 页面，并选定预期的状态码。如果该页面可能以 HTTP 200 返回错误，还应要求响应中包含一小段仅在成功时才出现的文本。
3. 开始检查。打开 **结果 → 有效**，展开一条响应，确认服务的响应符合预期。仅仅连接成功是不够的。
4. 复制或导出一个符合条件的代理。如果列表较短，请先检查失败原因和国家/地区筛选器，再增加检查量。

![显示状态和延迟的结果表格](assets/screenshots/results-dark.png)

如需在 CLI 中检查不含凭据的本地列表，请将文件名和 URL 替换为您自己的。该命令会创建一个单独的数据文件夹。

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## 连接应用

打开 **网关**，启动本地监听器并复制其显示的地址，然后将它填入应用的代理设置。常见的值为 `http://127.0.0.1:8899` 和 `socks5h://127.0.0.1:8899`。请使用应用中实际显示的端口。除非您明确打算共享访问，否则请保持局域网访问关闭。

在该应用中测试您自己的页面。如果浏览器无法连接，请检查网关是否至少有一个当前符合条件的代理，并且仍在运行。停止监听器后，请恢复浏览器之前的代理设置。敏感流量只能通过可信端点传输。

<a id="export"></a>

## 导出结果

在 **结果** 中，请先应用筛选条件并核对数量。TXT 每行一个地址，CSV 适合表格，JSON 适合供其他程序使用。导出的文件是当时的快照，使用旧文件前请重新检查其中的代理是否仍然有效。请勿在公开的 issue 中提供凭据、私有列表和诊断报告。

如需再次导出已有的测量结果而不进行新的检查，请使用与之前相同的目录。

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## 故障排查

### 测速时进度停滞

首轮检查时，请将测速 URL 留空。测速时只选择少量代理，并使用您自己拥有的文件。从检出的源码运行时，请同时限制字节数和总下载时间，例如 `--speedtest-bytes 5000000 --speedtest-timeout 12`。计时涵盖整个下载过程，包括缓慢但持续的传输。[测速限制](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### 没有出现有效结果

请检查原始目标、预期响应、上次检查时间和所选配置文件。如果目标返回 429 或 503，请遵守其建议的等待时间。如果只有某一个账户登录失败，请在其私有存储中检查该账户及其到期日期。[错误消息](error-messages.md) · [详细指南](guide.md)

仅提供英文版的章节：[本地 API](manual.en.md#api) · [常见问题](manual.en.md#faq) · [各部分的高级选项](manual.en.md)
