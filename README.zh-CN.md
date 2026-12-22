# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · **简体中文**

[下载](README.md#download-333) · [使用手册](docs/manual.en.md) · [VPN](docs/vpn-personal.md) · [计划](docs/next.md#en)

*使用手册和其他链接目前为英文或俄文。*

**找到真正能访问你所需服务的免费代理。**

不需要自备列表：Proxy Workbench 会从公开来源收集代理地址，再向你选择的服务发送真实请求，只保留返回预期结果的代理。你可以看到响应时间和失败原因，把可用的代理导出为 TXT 或 CSV，或者让程序通过一个本机网关地址使用它们。你也可以导入自己的代理。

**[在线演示](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[下载 3.3.3](README.md#download-333)**

![Proxy Workbench 的检查结果：响应时间与每次检查的结论](docs/assets/screenshots/results-dark.png)

## 主要功能

- **收集并比较来源。** 从公开来源自动收集代理，也可以添加自己的列表。
- **按你的实际用途检查。** 选择一个或多个你有权测试的服务，用状态码或页面内容定义“成功”，并查看延迟、国家和失败原因。
- **直接使用结果。** 筛选并导出，或使用本机 HTTP/SOCKS5 网关；还提供本地 API、MCP 和 n8n 集成。

## 下载

支持 Windows、macOS 和 Linux。下载链接、SHA-256 校验方法和安装步骤见[英文 README 的下载部分](README.md#download-333)。3.3.3 的 Mac 和 Windows 版本没有发布者签名，打开文件之前请先核对 SHA-256。

**Workbench VPN** 是单独的 Android 应用（Android 10 及以上，ARM64），用于连接你自己的服务器，不提供 VPN 服务器。

## 许可

MIT，见 [LICENSE](LICENSE)。

> 本页是简短的中文介绍，完整说明以[英文 README](README.md) 为准。
