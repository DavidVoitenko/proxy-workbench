---
layout: guide
lang: ja
title: "古い iPhone：自分の iOS バージョンに入る無料アプリ"
description: "iOS バージョン別の無料 App Store アプリ一覧と、iOS 12、13、14 の iPhone でできることです。"
entrance: open
order: 14.2
---

# 古い iPhone：自分の iOS バージョンに入る無料アプリ

[English](iphone-old.md)

<b>設定 → 一般 → 情報</b>で iOS のバージョンを確認します（[Apple](https://support.apple.com/109065)）。iOS 15 以降では、主な無料 App Store アプリ 5 つがそのまま入ります。iOS 12〜14 では、[Fair VPN](https://apps.apple.com/app/id1533873488) や [OneClick](https://apps.apple.com/app/id1545555197) を使うか、iPhone にアプリを入れずに自宅 Wi-Fi のパソコン経由で接続してください。

| iOS バージョン | 無料アプリ（開発元） | 知っておくと便利なこと |
| --- | --- | --- |
| iOS 15.5 以降 | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532)（Holistic Resilience）と iOS 15.0 向けの全アプリ | [サーバーページ](https://proxyworkbench.com/servers.ja.html)にワンタップの <b>Hiddify</b> ボタンがあります |
| iOS 15.0 以降 | [Karing](https://apps.apple.com/app/id6472431552)（SUPERNOVA NEBULA LLC）、[Happ - Proxy Utility](https://apps.apple.com/app/id6504287215)（Flyfrog LLC）、[Streisand](https://apps.apple.com/app/id6450534064)（ARCADIA ODYSSEY INC.）、[V2Box - V2ray Client](https://apps.apple.com/app/id6446814690)（techlaim） | [サーバーページ](https://proxyworkbench.com/servers.ja.html)のサブスクリプションリンクを貼り付けます。[5 つの無料アプリの表](iphone-apps.ja.md)も見てください |
| iOS 14.0〜14.8 | [OneClick](https://apps.apple.com/app/id1545555197)（WE MUM PTY LTD）、[Fair VPN](https://apps.apple.com/app/id1533873488)（UltraReach Internet Corp.） | OneClick は Shadowsocks、Trojan、VMess に対応しています。[暗号化 DNS プロファイル](iphone-dns-proxy.ja.md)も使えます（[Apple](https://support.apple.com/102400)） |
| iOS 13.0〜13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488)（UltraReach Internet Corp.）、[1.1.1.1](https://apps.apple.com/app/id1423538627)（Cloudflare Inc.） | 1.1.1.1 は暗号化 DNS と WARP を使えますが、厳しいネットワークではブロックされることがあります |
| iOS 12.0〜12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488)（UltraReach Internet Corp.） | VLESS、VMess、Trojan、Shadowsocks に対応しています |

必要な iOS バージョンと無料であることは App Store（`itunes.apple.com/lookup`）で確認済みです。

## iOS 12〜14 でやること

1. [Fair VPN](https://apps.apple.com/app/id1533873488)（iOS 12 以降）または [OneClick](https://apps.apple.com/app/id1545555197)（iOS 14 以降）をインストールします。使えるアプリは Apple アカウントの国によって変わります。
2. [サーバーページ](https://proxyworkbench.com/servers.ja.html)を開き、自分の国以外の国のリンクをコピーするか、自分のサーバーキーを貼り付けます。古いアプリは新しいプロトコル（REALITY や Hysteria2 など）に対応せず表示しないことがあるため、通常の VLESS、VMess、Trojan、Shadowsocks の項目か自分のサーバーを選んでください。
3. iPhone にアプリが入らない場合は、パソコンから<b>アプリなしで、この Wi-Fi 経由</b>（[手順](phone-iphone.ja.md#2-アプリなしでこのwi-fiを使う)）または Linux の[ホームゲートウェイ](home-gateway.ja.md)を使ってください。どちらも Wi-Fi があるどの iOS バージョンでも動きます。

これらのアプリはほかの人が作っており、このプロジェクトでは管理していません。有料の偽物を入れないように、App Store で開発元名を確認してください。

無料サーバーは見知らぬ人が運営しており、どのサイトを開いたかがわかります。その接続中はパスワードを入力したり、銀行のサイトやアプリを開いたりしないでください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
