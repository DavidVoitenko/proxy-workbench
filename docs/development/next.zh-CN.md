# 产品路线图

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## 接下来要做什么

目标：**按一下按钮，让家里的每台设备都能上网。**接下来计划做这些：

| 功能 | 用途 | 具体内容 |
| --- | --- | --- |
| **上架浏览器扩展** | 适用于不能安装其他软件的电脑 | Chrome、Firefox 和 Edge：一个按钮和网站列表，可从浏览器商店安装。 |
| **路由器** | 设置一次，全家都能用 | 先为 OpenWrt 路由器提供带同一开关的软件包，再支持其他路由器。 |
| **为 iPhone 和 Apple TV 开发专属应用** | 不用再找其他应用 | 首先需要付费注册 Apple 开发者账号。 |
| **为 Windows 和 Mac 提供签名应用** | 安装时不再出现系统警告 | 为 Windows 和 Mac 提供签名安装程序，并支持 WinGet、Microsoft Store 和 Homebrew。 |
| **Google Play 和 F-Droid** | 一步安装和更新 Android 应用 | 将 Workbench VPN 发布到 Google Play 和 F-Droid。 |
| **手机共享 VPN 时支持 UDP 和语音** | 不用路由器，也能通过手机在线玩游戏和语音聊天 | Android 共享 VPN 时转发 UDP 和语音聊天。目前商店、视频和下载已通过代理连接。 |
| **游戏连接检查中的丢包检测** | 开始比赛前发现不稳定的服务器 | 在 Android 和电脑上测量 UDP 丢包，并同时测量响应时间。 |
| **只让这些应用通过 VPN** | 浏览器走 VPN，银行应用和游戏直接联网 | 像 Android 上一样，在电脑上用一个开关切换。 |
| **各地的可用情况地图** | 提前了解哪种方式适用于你的运营商 | 用户自愿提交报告，不提供地址或姓名，结果按国家汇总。 |
| **家庭服务器** | 亲友共用一台服务器，他们不用设置任何东西 | 通过链接邀请，设置使用限额；旧地址关闭后可以换新地址。 |
| **独立安全审查** | 信任不只建立在我们的承诺上 | 请外部机构审查 VPN 和 Android 应用，并公开审查报告。 |
| **电影和视频网站指南** | 了解电影在哪个国家可以观看 | 为常见视频服务提供分步指南，并在点击播放前检查。 |
| **对准电脑摄像头的二维码** | 不用输入内容，就能把服务器从手机转到电脑 | 应用可以用摄像头扫描二维码，也可以读取图片中的二维码。 |

这些都是计划，不是承诺：目前没有日期，先后顺序也可能调整。 [投票选出优先事项](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas) · [提出你的想法](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) · [认领一项小任务](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)

## 4.1.0 版本已有功能

电脑和 Android 上都能一键连接 VPN，也支持用遥控器操作 Android TV。提供“封闭”和双重防护，电脑和手机上都有免费代理；iPhone、游戏机、电视和路由器可以通过电脑连接。手机可以用二维码共享 VPN，在陌生 Wi-Fi 下自动连接，还能换个图标并加锁隐藏应用；换新手机时只需一个代码。当前服务器停止响应后，手机约三秒就会切换到另一台。应用会按用途选择服务器，例如视频、通话、游戏或 AI。GitHub 每三小时检查一次服务器和免费代理列表。[查看应用的全部功能](../readme/README.zh-CN.md#everything)

完整的功能列表和状态见[互动路线图](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)，目前只有俄文版。
