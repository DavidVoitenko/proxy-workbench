---
layout: guide
lang: zh-CN
title: "适合学生的免费 VPN（个人设备使用指南）"
description: "在个人笔记本或手机上无需账号或银行卡即可打开公开学习资源，同时遵守校园网络规则。"
entrance: open
order: 68
---

# 适合学生的免费 VPN（个人设备使用指南）

[English](free-vpn-for-students.md)

Proxy Workbench 免费开源，不要求账号或银行卡，在当地规则允许的情况下，学生可以在个人笔记本和手机上使用。在由学校或大学管理的电脑上，请遵守校园规定，并联系 IT 审核被屏蔽的学习网站，不要绕过网络过滤。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在学习时安全使用

1. 先查看所在学校或大学的网络规定（[工作场所使用](use-at-work.zh-CN.md)、[教师与图书管理员](teachers-and-libraries.zh-CN.md)）。
2. 访问期刊和论文时，优先尝试官方渠道：图书馆代理、[eduroam](https://eduroam.org/)、[OpenAthens](https://www.openathens.net/)，或通过 [Unpaywall](https://unpaywall.org/) 获取合法的开放获取副本。
3. 在个人设备上，从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载 Proxy Workbench（如果只需在浏览器中使用，也可以加载[浏览器扩展](extension.zh-CN.md)）。
4. 如果同时运行大学 VPN，请保持 **整台电脑** 关闭，并把校园门户和图书馆域名添加到 **除以下网站外的全部**（[大学 VPN 指南](university-vpn.zh-CN.md)）。
5. 查阅公开参考资料时点击 **连接**；登录考试系统、校园门户、邮箱或银行前请点击 **断开连接**。

切勿通过陌生人的免费服务器输入密码、考试登录信息或个人文档（[它安全吗？](is-it-safe.zh-CN.md)）。登录账号或处理日常课程时，[自己的服务器](own-server.zh-CN.md)更稳定，也只属于您自己。

## 可以和大学 VPN 一起使用吗？

可以，使用仅浏览器模式即可。保持 **整台电脑** 关闭，在 **所有方式与设置 → 选择哪些网站走连接 → 除以下网站外的全部** 中添加所有大学域名，点击 **保存**，并保持 **始终隐藏我的地址** 关闭（[分步指南](university-vpn.zh-CN.md)）。

## 学习网站在大学电脑上被屏蔽了怎么办？

不要在学校或大学管理的电脑上绕过过滤。请使用[学校或大学网络屏蔽网站](school-or-university-block.zh-CN.md)中的现成申请模板，把准确网址和课程名称发给 IT 服务台或图书管理员。

## 通过免费服务器参加考试或登录校园门户安全吗？

不安全。免费服务器由陌生人运行，他们能看到您的 IP 地址和访问的网站名称。登录前请务必断开连接，或将校园域名加入 **除以下网站外的全部**。

## 如果还是不行

- **校园门户拒绝连接。** 将所有大学子域名添加到 **除以下网站外的全部**，保存后刷新页面。
- **学校或大学管理的笔记本阻止安装或修改代理设置。** 请联系校园 IT，不要强行改动设备策略。
- **校园 Wi-Fi 要求先登录。** 先在浏览器打开任意普通网页完成登录，应用之后会继续查找。
- **网络只允许访问获准的网站。** 请查看[只有允许的网站能打开](allowed-sites-only.zh-CN.md)了解哪些方式仍可用。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
