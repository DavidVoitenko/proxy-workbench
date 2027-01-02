---
layout: guide
lang: zh-CN
title: "Workbench VPN 在 Android 上需要哪些权限？"
description: "了解 Android 为什么会请求 VPN 访问、相机、通知和更新权限。"
entrance: open
order: 2.1
---

# Workbench VPN 在 Android 上需要哪些权限？

[English](android-permissions.md)

手机提示该应用可以监控网络流量，您需要决定是否允许。

1. 确认该提示是在您在 [Workbench VPN](phone-android.zh-CN.md) 中点按 **连接** 之后出现的。如果您没有发起连接，请取消。
2. 决定您信任谁来处理连接。VPN 权限允许应用转发流量。运行服务器的人可以看到您访问了哪些网站。[谁能看到什么](is-it-safe.zh-CN.md)
3. 将其他权限请求与下表核对。参考 [Android 说明](https://support.google.com/android/answer/9431959)在手机设置中查看权限。

## 各项权限的作用

| 权限 | 用途 |
| --- | --- |
| 互联网和网络状态 | 连接服务器并检测网络变化。 |
| 前台服务及其 VPN 专用类型 | 离开应用后保持连接运行。 |
| 通知 | 显示连接状态和 VPN 控制按钮。 |
| 重启后启动 | 检查之前的 VPN 状态，重新连接或提醒您 VPN 已关闭。 |
| 相机 | 在您主动操作时扫描二维码。您也可以改为粘贴链接。 |
| 生物识别 | 如果您设置了应用锁，让系统验证您的身份。 |
| 安装应用包及无需再次提示即可更新 | 向 Android 提供经校验的 Workbench VPN 自身更新。允许后，Android 可自动安装。 |

为了让您选择应用，VPN 会向 Android 查询已安装的应用列表。应用名称只留在您的手机上。[AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) 中的权限列表不包含麦克风、通讯录、短信、位置信息或所有文件访问权限。打开您选定的文件只会授予对该文件的访问权限。有关应用保存的数据以及会连接的地址，请参阅[隐私](../privacy.md)。

## 如果提示看起来不熟悉

请取消并[检查应用的来源](phone-android.zh-CN.md)。不要因为聊天中有人要求就授予额外权限。如需帮助，只需分享提示文字，不要包含验证码或个人信息。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
