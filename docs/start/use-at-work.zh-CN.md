---
layout: guide
lang: zh-CN
title: "可以在工作中使用 Proxy Workbench 吗？"
description: "AGPL-3.0 和 GPL-3.0 允许商业和内部使用。用通俗语言解释许可证含义，以及应该问 IT 管理员什么。"
entrance: open
order: 4.8
---

# 可以在工作中使用 Proxy Workbench 吗？

[English](use-at-work.md)

可以。Proxy Workbench 的开源许可证允许在公司免费使用，包括商业用途和内部工作。在公司电脑上安装或在公司网络上运行前，请先询问您的 IT 管理员。本页不构成法律建议。

## 通俗了解 AGPL-3.0 和 GPL-3.0

- **电脑程序、Python 包和容器：** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE)。
- **Android 应用：** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)（内置 Mihomo 引擎）。
- **内部和商业使用：** 允许免费使用。在同一组织内部运行副本不属于分发（[GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)）。
- **仅在公司内部使用的修改：** 如果没有组织外部的人获得修改后的副本或通过网络访问它，您不需要公开这些修改。
- **对外分发或通过网络提供服务：** 如果您将修改后的副本提供给他人，或依据 AGPL-3.0 让外部用户通过网络使用修改后的版本，就必须按相同许可证提供修改后的源代码（[AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)）。
- **不提供任何担保。** 更多内容：[许可证](../program/licences.md)。

## 工作电脑与公司数据

1. **先询问 IT 管理员。** 公司制度通常会限制安装应用、更改代理/DNS 设置或绕过企业防火墙。
2. **切勿通过陌生人的服务器传输工作数据。** 免费公共服务器和代理归陌生人所有，他们能看到网站名称和未加密流量（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。处理工作任务时，请只使用公司批准的代理或[自己的服务器](own-server.zh-CN.md)。
3. **用于安全审查。** 每个目标主机和本地文件都记录在[隐私技术参考](../privacy-technical.md)中。可通过 `PROXY_WORKBENCH_UPDATES=off` 关闭自动更新检查。
4. **在应用内查看许可证。** 在电脑上打开 **使用说明 → 许可证**。在 Android 上打开 **更多 → 帮助 → 许可证**。

也请查看当地规定：[在您所在的地方使用 VPN 合法吗？](is-vpn-legal.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
