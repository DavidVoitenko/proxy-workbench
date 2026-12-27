---
layout: guide
lang: ja
title: "iPhone 標準の VPN：できることとできないこと"
description: "iPhone の設定で自分の IKEv2 サーバーは使えるのに、VLESS や WireGuard、公開サーバーリストは使えない理由。"
entrance: open
order: 14.9
---

# iPhone 標準の VPN：できることとできないこと

[English](iphone-built-in-vpn.md)

App Store からアプリを入れずに、Apple 標準の<b>設定 → VPN</b>または `.mobileconfig` プロファイルだけで iPhone の VPN を使いたい場合のガイドです。

## VPN Gate

運営者は見知らぬ人です。アクセス先のアドレスを確認、記録できます。L2TP/IPsecは古い暗号化方式と公開された共有キーを使います。

[アプリもApp Storeも使わない方法](https://proxyworkbench.com/iphone.ja.html#builtin) · 前回の確認結果を表示

確認日を見てください。一覧は自動更新されません。Safariでプロファイルをダウンロードし、開いて「許可」をタップします。設定で「ダウンロード済みのプロファイル」を開きます。署名はありません。インストール前にVPN Gateの接続だけが含まれ、証明書やデバイス管理がないことを確認してください。

「一般 → VPNとデバイス管理 → VPN」でサーバーを選び、VPNをオンにします。接続が切れるとVPNを通さずに通信する場合があります。別のサーバーを手動で選んでください。すべて削除するには「Proxy Workbench · VPN Gate」を開き、「プロファイルを削除」をタップします。

[VPN Gate](https://www.vpngate.net/en/)でL2TP/IPsecサーバーを選び、運営者の利用条件を確認します。VPNの一覧でL2TPの構成を追加し、サーバーのアドレスと[接続情報](https://www.vpngate.net/en/howto_l2tp.aspx)を入力します。すべての通信をVPN経由にするかどうかを選び、保存します。

## IKEv2

[Apple 製品用に自分の IKEv2 サーバーを設定する](iphone-own-server.ja.md)

**スマートフォンなどの端末 → iPhoneとApple TV → 標準搭載のVPN**

自分のサーバーには標準搭載のVPNがおすすめです。設定後はこのパソコンがなくても使えます。自分のサーバーのプロファイルだけを使い、インストール前にアドレスと証明書を確認してください。 256 KB以下のXML形式のIKEv2プロファイルを選んでください。

**QR コードを表示** · 自宅のネットワークで5分以内に1回だけダウンロード. コードは他の人に見せないでください。同じネットワークでSafariを使って開きます。警告が出たらアドレスと証明書のフィンガープリントを照合してください。ダウンロードを許可し、8分以内に「設定」→「プロファイルがダウンロード済み」→「インストール」を選んでください。

**ダウンロードをキャンセル** · [sing-box](iphone-auto-switch.ja.md)

- <b>できること：</b>手動または `.mobileconfig` プロファイルで追加した<b>自分の IKEv2 サーバー</b>（たとえば strongSwan）に接続できます。最新の暗号化（AES-256-GCM や SHA2-256 など）、ユーザー名とパスワード（EAP）、証明書や共有シークレット、MOBIKE、オンデマンドルールに対応しています。また、暗号化 DNS 用の `.mobileconfig` プロファイル（`proxy-workbench unblock share --dns`）も受け付けますが、DNS だけでは VPN になりません。
- <b>できないこと：</b>Apple 標準のクライアントは `VLESS`、`VMess`、`Trojan`、`Shadowsocks`、`Hysteria 2`、`TUIC`、`WireGuard` には対応していません。

1. すでに自分の IKEv2 サーバーを運用している場合は、<b>設定 → 一般 → VPNとデバイス管理 → VPN → VPN構成を追加</b>を開き、<b>IKEv2</b> を選んで、サーバ、リモート ID、ローカル ID とログイン情報または証明書を入力し、オンにします。
2. IKEv2 サーバーから `.mobileconfig` ファイルを受け取った場合は、<b>Safari</b> で開き（ほかのブラウザーは保存するだけです）、<b>許可</b>をタップしてから 8 分以内に<b>設定 → プロファイルがダウンロード済み → インストール</b>を開きます（[Apple](https://support.apple.com/102400)）。
3. パソコンなしで iPhone から公開サーバーリストや VLESS、Trojan、Shadowsocks、WireGuard のキーを使うには、代わりに App Store の無料アプリを 1 つ入れます。[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)と[iPhone の無料サーバー：Happ、Streisand、Karing、Hiddify、V2Box](iphone-apps.ja.md)をご覧ください。
4. アプリをインストールできず、同じ Wi-Fi にパソコンがある場合は、1 行の Wi-Fi プロキシか暗号化 DNS プロファイルを使います。[1 ファイルの暗号化 DNS と 1 行の Wi-Fi プロキシ](iphone-dns-proxy.ja.md)をご覧ください。

## うまくいかないとき

- <b>標準の IKEv2 が接続中のまま止まる、または切れる。</b> ネットワークが IKEv2（UDP 500/4500）をブロックしているか、サーバーが新しい iOS で非対応の古い暗号方式を使っている可能性があります。[Hiddify または Karing](iphone.ja.md) で偽装付きのプロトコルに切り替えてください。
- <b>ダウンロードした `.mobileconfig` が消えた。</b> 8 分以内に<b>設定 → プロファイルがダウンロード済み</b>からインストールしてください。古いプロファイルは<b>設定 → 一般 → VPNとデバイス管理</b>で削除できます。
- <b>iPhone にどの方法が合うかわからない。</b> [iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)の短い 3 つの質問に答えてみてください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
