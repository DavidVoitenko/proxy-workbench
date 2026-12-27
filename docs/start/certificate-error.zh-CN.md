---
layout: guide
lang: zh-CN
title: "证书错误：被篡改还是正常网络问题？"
description: "浏览器警告证书有问题时该检查什么，以区分伪造和时钟、Wi-Fi 或办公网络问题。"
entrance: both
order: 2.5
---

# 证书错误：被篡改还是正常网络问题？

[English](certificate-error.md)

浏览器警告网站证书有问题或提示连接不是私密连接，您需要判断继续访问是否安全。

1. 停下来，不要继续访问。绝对不要在有证书警告的页面输入密码、银行卡信息或验证码。
2. 检查设备的日期和时间。时钟或时区不正确会让有效证书看起来已过期或尚未生效（[Chrome 帮助](https://support.google.com/chrome/answer/6098869)、[Firefox 帮助](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)）。请开启自动设置时间并刷新页面。
3. 检查公共 Wi-Fi 和陌生人的服务器。在酒店或咖啡馆，请先完成网络登录页面。如果正在使用免费服务器或代理，请断开或切换服务器。请阅读有关[证书检查](../vpn/certificate-errors.md)以及应用如何处理公共服务器的说明（[防范陌生人的服务器](../vpn/strangers-servers.md)）。
4. 检查是否是办公网络或杀毒软件的 HTTPS 扫描。打开警告详情查看证书颁发者，并咨询 IT 管理员。要在 Proxy Workbench 中测试您自己的内部 HTTPS 服务，请仅针对该单个站点批准经管理员 SHA-256 核验的根证书（[用于单个服务的企业 CA](../gateway/personal-ca.md)、[企业 CA](../gateway/corporate-ca.md)）。
5. 离线 Wi-Fi 传输时出现一次本地警告属于正常情况。使用[无网络传递应用](without-internet.zh-CN.md)接收应用时，由于页面来自对方设备，浏览器会发出警告。请仅使用您信任的人展示的二维码。输入数字前，先核对对方屏幕上的地址。
6. 检查是否只有单个网站在不同网络上都出错。如果其他 HTTPS 网站都能正常打开，可能是该网站所有者的证书已过期或配置有误。

## 如果还是不行或您已经继续访问了

断开与陌生人服务器的连接，切换到正常网络或[您自己的服务器](own-server.zh-CN.md)。如果您在出现警告后输入了密码或卡号，请按[这安全吗？](is-it-safe.zh-CN.md)中的恢复步骤操作。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
