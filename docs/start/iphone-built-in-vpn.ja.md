---
layout: guide
lang: ja
title: "iPhone 標準の VPN：できることとできないこと"
description: "iPhone の設定で自分の IKEv2 サーバーは使えるのに、VLESS や WireGuard、公開サーバーリストは使えない理由。"
entrance: open
order: 14.8
---

# iPhone 標準の VPN：できることとできないこと

[English](iphone-built-in-vpn.md)

App Store からアプリを入れずに、Apple 標準の<b>設定 → VPN</b>または `.mobileconfig` プロファイルだけで iPhone の VPN を使いたい場合のガイドです。

- <b>できること：</b>手動または `.mobileconfig` プロファイルで追加した<b>自分の IKEv2 サーバー</b>（たとえば strongSwan）に接続できます。最新の暗号化（AES-256-GCM や SHA2-256 など）、ユーザー名とパスワード（EAP）、証明書や共有シークレット、MOBIKE、オンデマンドルールに対応しています。また、暗号化 DNS 用の `.mobileconfig` プロファイル（`proxy-workbench unblock share --dns`）も受け付けますが、DNS だけでは VPN になりません。
- <b>できないこと：</b>Apple 標準のクライアントは `VLESS`、`VMess`、`Trojan`、`Shadowsocks`、`Hysteria 2`、`TUIC`、`WireGuard` には対応していません。公開サーバーリストは標準の VPN 設定では接続できません。Proxy Workbench の自分用サーバー設定は IKEv2 ではなく Mihomo をインストールするため、完成済みの VPN 用 `.mobileconfig` プロファイルは生成しません。さらに IKEv2 には通信の偽装がないため、VPN プロトコルを制限するネットワークでは簡単にブロックされます。

1. すでに自分の IKEv2 サーバーを運用している場合は、<b>設定 → 一般 → VPNとデバイス管理 → VPN → VPN構成を追加</b>を開き、<b>IKEv2</b> を選んで、サーバ、リモート ID、ローカル ID とログイン情報または証明書を入力し、オンにします。
2. IKEv2 サーバーから `.mobileconfig` ファイルを受け取った場合は、<b>Safari</b> で開き（ほかのブラウザーは保存するだけです）、<b>許可</b>をタップしてから 8 分以内に<b>設定 → プロファイルがダウンロード済み → インストール</b>を開きます（[Apple](https://support.apple.com/102400)）。
3. パソコンなしで iPhone から公開サーバーリストや VLESS、Trojan、Shadowsocks、WireGuard のキーを使うには、代わりに App Store の無料アプリを 1 つ入れます。[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)と[iPhone の無料サーバー：Happ、Streisand、Karing、Hiddify、V2Box](iphone-apps.ja.md)をご覧ください。
4. アプリをインストールできず、同じ Wi-Fi にパソコンがある場合は、1 行の Wi-Fi プロキシか暗号化 DNS プロファイルを使います。[1 ファイルの暗号化 DNS と 1 行の Wi-Fi プロキシ](iphone-dns-proxy.ja.md)をご覧ください。

## うまくいかないとき

- <b>標準の IKEv2 が接続中のまま止まる、または切れる。</b> ネットワークが IKEv2（UDP 500/4500）をブロックしているか、サーバーが新しい iOS で非対応の古い暗号方式を使っている可能性があります。[Hiddify または Karing](iphone.ja.md) で偽装付きのプロトコルに切り替えてください。
- <b>ダウンロードした `.mobileconfig` が消えた。</b> 8 分以内に<b>設定 → プロファイルがダウンロード済み</b>からインストールしてください。古いプロファイルは<b>設定 → 一般 → VPNとデバイス管理</b>で削除できます。
- <b>iPhone にどの方法が合うかわからない。</b> [iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)の短い 3 つの質問に答えてみてください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
