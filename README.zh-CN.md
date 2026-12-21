# Proxy Workbench

[English](README.md) · [Русский](README.ru.md) · 简体中文

![Proxy Workbench：配置列表与详情](docs/screenshots/main.png)

一款面向 Windows 的便携式桌面工具，用于检查 SOCKS5 / HTTP(S) 代理、管理代理配置文件，并通过真实的 sing-box 内核运行本机 SOCKS5 / HTTP 入站。你可以添加代理，查看它们是否正常工作以及出口 IP、国家和延迟，将可用的代理固定下来，然后一键启动本机入站，让浏览器、机器人或其他程序通过它访问网络。

> 本页是简短的中文介绍。完整文档（功能说明、快速开始、Telegram 代理、开发与测试）请参阅[英文 README](README.md)。

## 功能

- 以原始 URL 或 JSON 格式导入和编辑 SOCKS5 / HTTP(S) 代理配置文件。
- 批量检查：可用性、出口 IP、国家、延迟、GeoIP 数据，以及可选的测速。
- 固定可用的代理，并通过真实的 sing-box 内核运行本机 SOCKS5 / HTTP 入站。
- 可选的 Telegram 代理，用于在 Clash / sing-box 等工具中测试 MTProto 代理。
- 从应用内自动更新（GitHub Releases）。

## 下载

便携版为单个可执行文件 `ProxyWorkbench-vX.Y.Z-win64-portable.exe`，无安装程序，无需管理员权限（将 `X.Y.Z` 替换为最新版本号）。下载链接和校验和见[英文 README 的下载部分](README.md#download)与 [Releases](https://github.com/DavidVoitenko/proxy-workbench/releases) 页面。

## 许可

MIT —— 见 [LICENSE](LICENSE)。
