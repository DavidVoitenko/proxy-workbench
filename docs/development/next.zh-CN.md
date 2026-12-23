# 路线图

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## 接下来要做什么

我们的目标是：**按一下按钮，就能让家里的每台设备都连上互联网。** 电脑和 Android 手机已经支持。接下来依次做这些：

| 计划 | 用途 | 从哪里开始 |
| --- | --- | --- |
| **手机追上电脑** | 只用手机，不用电脑 | 查找免费代理、指定必须能打开的网站、无需服务器使用 Telegram，以及支持 32 位处理器的手机。 |
| **电视** | 打开您所在国家无法使用的视频和应用 | 为 Android TV 和 Google TV 制作 Workbench VPN，方便用遥控器操作。其他电视可通过路由器或电脑连接。 |
| **PlayStation、Xbox、Nintendo Switch** | 游戏主机不能安装 VPN | 由电脑或手机分享已受保护的网络。还会单独测试游戏：延迟、语音聊天和 NAT 类型。 |
| **路由器** | 设置一次，让家里所有设备都能使用 | 先为 OpenWrt 制作一个带同样按钮的软件包，再支持其他路由器。 |
| **iPhone 和 Apple TV 专用应用** | 不必再找其他应用 | 需要付费注册 Apple 开发者账号。 |
| **浏览器扩展** | 适用于无法安装程序的电脑，例如工作电脑 | 支持 Chrome、Firefox 和 Edge；提供一个按钮和网站列表。 |
| **游戏模式** | 降低延迟，让语音聊天正常工作 | 根据延迟和丢包选择服务器，支持 UDP，并在游戏启动前进行检查。 |
| **每小时更新的已检测列表** | 几秒内找到第一个可用代理 | 项目服务器检查公开列表，并向应用提供签名结果。其他人的流量不会经过这台服务器。 |
| **各地可用情况地图** | 提前了解哪种方式适合您的运营商 | 用户可自愿提交不含地址和姓名的报告，再按国家汇总。 |
| **家庭服务器** | 亲友共用一台服务器，他们无需设置 | 通过链接邀请，设置使用限制；旧地址被封后可以更换。 |
| **应用商店** | 一步安装 | F-Droid、Google Play、Microsoft Store、Homebrew。 |
| **独立安全审查** | 用审查结果建立信任 | 请外部机构审查 VPN 和 Android 应用，并公开报告。 |

这些是计划，不是承诺：目前没有确定日期，先后顺序也可能调整。[提出建议或认领任务](https://github.com/DavidVoitenko/proxy-workbench/issues)。

## 目前正在收尾

[俄文互动进度表](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [待验证](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [进行中](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

[Русский](next.md#ru) · [当前功能](../program/manual.en.md) · [下载](https://github.com/DavidVoitenko/proxy-workbench#download)

| 方向 | 接下来要做的事 |
| --- | --- |
| 开放互联网 | 在确实存在网络屏蔽的环境中测试绕过屏蔽的方法和白名单网络助手，并收集运营商报告。 |
| 手机和调制解调器 | 在实体设备上测试 Android 应用、向 iPhone 传送密钥，以及更换调制解调器地址。 |
| Windows、Mac 和 Linux | 在更多电脑上测试系统代理、加密 DNS 和系统隧道，也要检查睡眠唤醒和网络切换后的情况。 |
| 安装和更新 | 为 Windows 和 Mac 应用签名，并发布 WinGet 和 PyPI 软件包。 |
| 私有代理和云服务 | 使用真实的服务商账号，检查地址更换和费用估算。 |
| 代码 | 按模块整理文件夹，同时保持程序行为不变。 |

目前还没有确定完成时间。有些功能已经能在指定系统上试用。[详细进度表](implementation.ru.md)列出了尚未处理的请求和产品限制。这些事项目前还没有安排发布版本。
