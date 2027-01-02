---
layout: guide
lang: zh-CN
title: "您的 iPhone：一个适合您的方法"
description: "最多回答三个简短问题，即可获得一个在 iPhone 或 iPad 上打开被屏蔽网站的明确方法及全部步骤。"
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# 您的 iPhone：一个适合您的方法

[English](iphone.md)

我们在 App Store 没有自己的应用。请安装免费应用 sing-box 并添加我们的配置，或使用系统自带的 VPN。公共服务器由他人运营，我们不对这些服务器负责。

[sing-box · 可自定义的配置](iphone-auto-switch.zh-CN.md) · [无需安装应用或使用 App Store](iphone-built-in-vpn.zh-CN.md) · [将 Proxy Workbench 添加到主屏幕](iphone-home-screen.zh-CN.md)

在电脑版应用中打开 **手机和其他设备 → iPhone 和 Apple TV**。您可以[通过二维码传输配置](phone-iphone.zh-CN.md)、[设置 Apple TV](apple-tv.zh-CN.md) 以及[用快捷指令启动 VPN](iphone-auto-vpn.zh-CN.md)。

<div class="caution iphone-intro-caution" role="note"><p><strong>关于免费服务器：</strong>它们由陌生人运营，对方能看到您打开了哪些网站。请勿通过免费服务器打开银行应用、登录网银或输入密码。</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="第 {done} 题，共 {total} 题" data-done-label="适合您的方法已就绪" data-next-tpl="试试{way}" data-announce-tpl="推荐方法：{way}" data-reset-announce="已清除回答，从第一题重新开始。" markdown="1">
<section class="iphone-picker plate" aria-label="为您的 iPhone 选择一种方法" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">第 1 题，共 2 题</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>重新开始</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>您身边有电脑吗？</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">有</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">没有</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>您有自己的密钥或服务器吗？</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">有</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">没有</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">不知道那是什么</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>您想打开什么？</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">浏览器中的网站</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">所有应用</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">点按上面的一个选项，查看下一步。</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify（使用我们的列表）" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>最适合您的方法</span></p>

## 一键在 Hiddify 中添加我们的列表

这适用于 iPhone 或 iPad 上的所有应用，不需要电脑。只需从 App Store 安装一款免费应用，再添加我们的公开服务器列表（每 3 小时检查一次）。

1. 从 [App Store](https://apps.apple.com/app/id6596777532) 安装 **Hiddify Proxy & VPN**，开发者为 Holistic Resilience。应用免费，需要 iOS 或 iPadOS 15.5 或更高版本。
2. 打开 Hiddify。首次启动时，在 **Region** 下选择您当前所在的国家/地区（如果没有就选 **Other**），然后点按 **Start**。
3. 在 iPhone 上点按下方的一键按钮以添加完整服务器列表（或打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，在除您所在国家/地区外的任意一行点按 **Hiddify**）。允许打开 Hiddify。

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">将我们的列表添加到 Hiddify</a></p>

4. Hiddify 会询问 **Add profile?**，点按 **OK** 并等待列表添加完成。
5. 点按圆形大按钮 **Tap to connect**。Hiddify 会自动选择最快的服务器。
6. iPhone 会询问是否添加 VPN 配置：点按 **允许**，然后输入 iPhone 密码。此操作只需执行一次。
7. 等到显示 **Connected** 后，即可打开需要的网站或应用。

如果网站仍打不开，Hiddify 可能选中了您所在国家/地区的服务器：请点按大按钮下方的服务器卡片，换成其他国家/地区的服务器。

如果一键链接没有反应，请打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，点按 **复制链接**（或长按复制旁边的 **镜像** 链接），然后在 Hiddify 右上角点按 **+**，选择 **Clipboard**。以后如需更新列表，请点按配置卡片上的双向箭头按钮。Hiddify 由他人开发，本项目不控制它。

<div class="caution" role="note"><p>这些免费服务器由陌生人运营，对方能看到您打开了哪些网站。请勿通过它们输入密码或登录银行。</p></div>

更多详情：[不用电脑在 iPhone 上使用免费 VPN](iphone-without-computer.zh-CN.md)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">没有效果？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">试试下一种方法</button>
    <button type="button" class="station iphone-prev" hidden>上一种方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.zh-CN.html" hidden>打开帮助指南</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>最适合您的方法</span></p>

## Karing（Hiddify 不可用时的第二款应用）

如果您的 App Store 中没有 Hiddify、无法连接，或想使用下方的 iPhone 快捷指令自动化，请改用 **Karing**。Karing 免费（开发者为 Supernova Nebula LLC，需要 iOS 或 iPadOS 15.0 或更高版本）。

1. 从 App Store 安装 [Karing](https://apps.apple.com/app/id6472431552)。
2. 在 iPhone 上打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，在目标国家/地区那一行点按 **复制链接**（避开您自己所在的国家/地区）。如果 GitHub 打不开，请长按旁边的 **镜像** 链接并复制。
3. 打开 Karing，点按 **Accept & Continue**。选择您的语言后点按右上角 **Next**。在 **Country Or Region** 下选择您当前所在地区。点按 **Next**，然后在最后一个页面直接点按 **Done**，无需修改其他内容。添加列表的菜单会自动弹出。
4. 点按 **Import From Clipboard**，如果 iPhone 弹出提示，请允许粘贴。
5. 在 **Add Profile Link** 页面中地址已经自动填好。如果 **Remark** 为空，请输入任意名称。点按右上角的对勾，等到出现 **Added successfully** 后点按 **Ok**。
6. 点按左上角箭头返回主界面，再点按底部带有红色盾牌的圆形按钮。iPhone 询问是否添加 VPN 配置时，点按 **允许** 并输入密码。
7. 等盾牌变成绿色后，即可打开需要的网站或应用。

要关闭 VPN，再次点按同一个盾牌即可。Karing 每 12 小时会自动更新列表。如需手动刷新，请打开 **My Profiles** 并点按带箭头的云朵图标。请在 App Store 中核对开发者名称（Supernova Nebula LLC），以免装到付费山寨应用。

<div class="caution" role="note"><p>这些免费服务器由陌生人运营，对方能看到您打开了哪些网站。请勿通过它们输入密码或登录银行。</p></div>

更多详情：[不用电脑在 iPhone 上使用免费 VPN](iphone-without-computer.zh-CN.md#如果您的-app-store-中没有-hiddify)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">没有效果？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">试试下一种方法</button>
    <button type="button" class="station iphone-prev" hidden>上一种方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.zh-CN.html" hidden>打开帮助指南</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="自己的密钥" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>最适合您的方法</span></p>

## 您自己的密钥或服务器

如果您已经有服务器链接（`vless://`、`vmess://`、`ss://`、`trojan://`、`hysteria2://`、`tuic://`、`anytls://`、`wireguard://`）或 `https://` 订阅链接，可直接添加到 iPhone 上。无需电脑，出门也能继续使用。

1. 从第一个字母到最后一个字母，完整复制整行内容。
2. 从 [App Store](https://apps.apple.com/app/id6596777532) 安装 **Hiddify Proxy & VPN**（开发者为 Holistic Resilience）。如果您的 App Store 中没有它，请安装 [Karing](https://apps.apple.com/app/id6472431552)（开发者为 Supernova Nebula LLC）。
3. 在 Hiddify 中点按右上角的 **+**，再点按 **Clipboard**（如询问请允许粘贴）。在 Karing 中打开 **My Profiles**（或添加菜单），点按 **Import From Clipboard**，如果 **Remark** 为空就填一个名称，然后点按右上角的对勾。
4. 点按大型连接按钮（Karing 中为圆形盾牌）。iPhone 询问是否添加 VPN 配置时，点按 **允许** 并输入密码。
5. 打开需要的网站或应用。

**使用的是带用户名和密码的付费代理，或者想让电脑帮您生成二维码？** 请在电脑上打开 Proxy Workbench，选择 **互联网**，点击 **我有自己的代理**，粘贴这一行并点击 **检查并连接**。然后依次点击 **所有方式与设置**、**连接手机、电视、游戏机或路由器**、**iPhone 和 Apple TV** 和 **使用我的服务器**。用 iPhone 相机扫描二维码，并按页面操作。

请妥善保管您的链接：拿到链接的任何人都能使用您的服务器。托管服务商或代理卖家能看到流量去向。相关指南：[连接自己的服务器](i-have-a-key.zh-CN.md) · [通过自己的代理连接](own-proxy.zh-CN.md) · [搭建自己的服务器](own-server.zh-CN.md)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">没有效果？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">试试下一种方法</button>
    <button type="button" class="station iphone-prev" hidden>上一种方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.zh-CN.html" hidden>打开帮助指南</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="同一 Wi-Fi 下的电脑" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>最适合您的方法</span></p>

## 通过同一 Wi-Fi 下的电脑（一个二维码）

iPhone 上无需安装任何应用。电脑保持开机，即可通过家庭 Wi-Fi 将 VPN 连接共享给 Safari 和大多数应用。还没有 Proxy Workbench？[下载电脑版](https://proxyworkbench.com/download.zh-CN.html)。

如果希望只用一个文件完成设置，请选择 **iPhone 和 Apple TV → 家庭 Wi-Fi** 并[安装 Wi-Fi 描述文件](phone-iphone.zh-CN.md#2-不用应用通过当前-wi-fi)。默认情况下，如果电脑关机，Safari 会一直等待或显示错误。

下面的手动设置允许在连接失败时直接上网。

1. 在电脑上打开 Proxy Workbench，选择 **互联网**，点击 **连接** 并等待显示 **您已连接**。
2. 点击 **所有方式与设置**，然后依次点击 **连接手机、电视、游戏机或路由器**、**iPhone 和 Apple TV** 和 **无需应用，通过此 Wi-Fi**。屏幕会显示一个二维码。
3. 用 iPhone 相机对准二维码并打开页面。在该页面上点按 **复制地址**。
4. 在 iPhone 上打开 **设置 → Wi-Fi**，点按当前网络旁边的“i”。
5. 在最底部打开 **配置代理**，选择 **自动**，将地址粘贴到 **URL** 中，然后点按 **存储**。
6. 返回手机上的页面并点按 **检查**。

**注意事项：** 通话、游戏、邮件和部分即时通讯应用会绕过电脑（Telegram 在同一页面上有单独的按钮）。最多可同时连接 8 台设备。如果电脑关机或断线约一分半钟，iPhone 会在没有提示的情况下自动切回直接上网。**使用完毕后，请将“配置代理”改回“关闭”**，以免电脑关机后网页一直卡住打不开。

<div class="caution" role="note"><p>如果电脑使用的是免费服务器，它们由陌生人运营，对方能看到您打开了哪些网站。请勿通过它们输入密码或登录银行。</p></div>

更多详情：[连接 iPhone：三种方法](phone-iphone.zh-CN.md#2-不用应用通过当前-wi-fi)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">没有效果？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">试试下一种方法</button>
    <button type="button" class="station iphone-prev" hidden>上一种方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.zh-CN.html" hidden>打开帮助指南</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="家庭网关" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>最适合您的方法</span></p>

## 家庭网关（适用于所有应用，iPhone 无需装应用）

此方法适合在家中长期开机并用网线连接路由器的 Linux 电脑（NAS、Raspberry Pi 或安装 Docker 的迷你主机；请参阅[要求](home-gateway.zh-CN.md#适合我吗)）。Linux 电脑使用 Wi-Fi 不行，Windows 和 Mac 上的 Docker 也无法给容器分配家庭网络中的独立地址。iPhone 上无需安装任何东西，连上家庭 Wi-Fi 时所有应用的 IPv4 流量都会经过网关（请在路由器中关闭 IPv6，避免流量绕过网关）。

1. 将 [compose.gateway.yml](../../compose.gateway.yml) 下载到您的 Linux 设备文件夹中。
2. 根据 `ip route` 的结果在同目录下创建 `.env` 文件（数值用单引号括起来）：

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   有自己的密钥或订阅？把它填进 `PW_VPN_KEY='...'`，并删掉 `PW_VPN_STRANGERS`。
3. 启动容器：`docker compose -f compose.gateway.yml up -d`。
4. 等待 `docker compose -f compose.gateway.yml ps` 显示 `healthy`。
5. 输出 iPhone 需要填写的具体地址：

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   如果路由器会分配 IPv6，请先在路由器设置中关闭 IPv6，否则部分流量会绕过 VPN。

6. 在 iPhone 上打开 **设置 → Wi-Fi**，点按家庭网络旁边的“i”。打开 **配置 IP**，选择 **手动**，填入上方输出的 **IP 地址**、**子网掩码** 和 **路由器**，然后点按 **存储**。再打开 **配置 DNS**，选择 **手动**，删除旧的 DNS 条目，添加输出中的 **DNS** 地址，然后点按 **存储**。

出门或想恢复普通上网时，请将 **配置 IP** 和 **配置 DNS** 改回 **自动**。如果没有 VPN 服务器响应，IPv4 流量会被阻止，不会绕过 VPN 直接联网（在路由器中关闭 IPv6 后，所有流量都不会直连）。

<div class="caution" role="note"><p>使用 <code>PW_VPN_STRANGERS='yes'</code> 时，服务器由陌生人运营，对方能看到您打开了哪些网站（除非开启隐藏地址，否则我们列表中的银行、支付服务、卖家账号和政务服务会直接连接）。请勿通过免费服务器输入密码或登录银行。</p></div>

更多详情：[全家共享 VPN：游戏机、电视、iPhone](home-gateway.zh-CN.md)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">没有效果？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">试试下一种方法</button>
    <button type="button" class="station iphone-prev" hidden>上一种方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.zh-CN.html" hidden>打开帮助指南</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## 自动开启

想要一个一键开启 VPN 的按钮，请先在 sing-box 或您自己的 IKEv2 描述文件中连接一次。打开 **快捷指令**，点按 **+**，搜索“VPN”，选择“连接”并选定已保存的 VPN。然后将这个快捷指令添加到主屏幕。

要实现自动启动，请打开 **自动化 → + → App**，选择需要的应用，勾选 **打开时** 和 **立即运行**，然后选择刚才创建的快捷指令。您也可以[为陌生 Wi-Fi 添加规则](iphone-auto-vpn.zh-CN.md)。建立连接可能需要几秒钟。

要停止自动启动，请在“快捷指令”中关闭这条规则。如果 VPN 仍会自动重连，请检查 VPN 设置中的 **按需连接**。

</section>

更多 iPhone 指南：[全部五款免费应用](iphone-apps.zh-CN.md) · [旧款 iPhone (iOS 12–14)](iphone-old.zh-CN.md) · [连接 Wi-Fi 或打开应用时自动启动](iphone-auto-vpn.zh-CN.md) · [让单个应用绕过 VPN](iphone-exclude-app.zh-CN.md) · [更新 iOS 后失效](iphone-after-update.zh-CN.md) · [加密 DNS 和 Wi-Fi 代理](iphone-dns-proxy.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
