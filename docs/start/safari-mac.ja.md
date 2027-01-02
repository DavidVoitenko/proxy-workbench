---
layout: guide
lang: ja
title: "Mac の Safari を Proxy Workbench 経由で使う"
description: "ブラウザー拡張機能を使わず、macOS のシステムプロキシ設定で Safari を Proxy Workbench 経由にします。"
entrance: open
order: 41
---

# Mac の Safari を Proxy Workbench 経由で使う

[English](safari-mac.md)

Mac の Safari を Proxy Workbench 経由で使いたいときの手順です。ブラウザー拡張機能は Chrome と Firefox に対応しており、Safari には対応していません。

アプリがまだない場合は、[Mac にインストールする方法](mac.md)（英語）を見てください。

1. Mac で Proxy Workbench を開き、左側の<b>ネット</b>を選んで<b>接続</b>を押します。
2. <b>接続しました</b>または<b>オン（サーバーなし）</b>と表示されるまで待ちます。既定の<b>ブラウザーとほとんどのプログラム</b>モードでは、使用中の macOS のネットワークに HTTP と HTTPS のプロキシが設定され、Safari も自動でそれを使います（[Apple のプロキシ設定](https://support.apple.com/guide/mac-help/mchlp2591/mac)）。
3. ネットワークのプロキシ設定を変更するために macOS から管理者パスワードを求められたら、システム画面で承認します。
4. Safari を開き、サイトからどのアドレスが見えているか確認します（[速度と接続先を確認する](check-connection.ja.md)）。<b>オン（サーバーなし）</b>のときは、サイトには自分のアドレスが見えたままです。
5. 使い終わったら、アプリ内または Mac の時計の近くにあるメニューバーから<b>切断</b>を押します。以前の macOS のプロキシ設定に戻ります。

他人の無料サーバー経由でパスワードを入力したり、オンラインバンキングを使ったりしないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- <b>Safari がプロキシを使わない、または元の国が表示される。</b> <b>システム設定 → Apple Account → iCloud → プライベートリレー</b>で [iCloud プライベートリレー](https://support.apple.com/en-us/102602)を確認し、Proxy Workbench を使う間は一時停止するか、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにします。
- <b>macOS に適用された設定を確認したい。</b> Safari で<b>Safari → 設定 → 詳細 → プロキシ → 設定を変更</b>を開きます（[Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)）。
- <b>別の VPN がすでにオンになっている。</b> 切断するか、[Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)（英語）を見てください。
- <b>クラッシュ後にインターネットにつながらない。</b> Proxy Workbench を開き直すと設定が戻ります。または[VPN 後のインターネットを直す](fix-internet.ja.md)を見てください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
