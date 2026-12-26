---
layout: guide
lang: ja
title: "Telegram を使えるようにする"
description: "サーバーを用意したり、どこかに登録したりしなくても、Telegram のメッセージが届くようになります。"
entrance: open
order: 7
---

# Telegram を使えるようにする

[English](telegram.md)

パソコンではサーバーは必要ありません。アプリは `127.0.0.1` でローカルのウェブプロキシ（MTProto/SOCKS5）を起動し、ほかの人のサーバーを経由せずに、TLS WebSocket 内に Telegram を通して公式のウェブ入口（`web.telegram.org`、[Telegram MTProto transports](https://core.telegram.org/mtproto/mtproto-transports)）へ送ります。サーバーを使わない回避機能が有効なときはその経路でウェブ入口を通し、VPN 接続中にウェブアドレスが失敗したときは稼働中の VPN に戻します。通信事業者にはそのアドレスがわかります。メッセージはいつもどおり Telegram 自身が暗号化します。この方法はメッセージ用です。通話には[ボタン 1 つで接続](connect.ja.md)し、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにしてください。代わりに確認済みの SOCKS5 プロキシが必要ですか？[Telegram 向けの動作する無料プロキシ](free-telegram-proxy.ja.md)を見てください。

<b>使うボタン：Telegram 用にオンにする</b>

## パソコンで

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>すべての方法と設定</b>、<b>無料で使う：サーバー不要、Telegram</b>、<b>Telegram</b>の順に押します。
3. <b>Telegram 用にオンにする</b>を押します。ボタンが<b>Telegram で開く</b>に変わったら、もう一度押します。
4. Telegram に、アドレス `127.0.0.1` のプロキシサーバーについて小さな画面が表示されます。これは自分のパソコンです。<b>プロキシに接続</b>（Connect Proxy）を押します。
5. 数秒するとチャットが更新されます。

<img src="../assets/screenshots/open/telegram-on.ja.webp" alt="Telegram が有効で「Telegram で開く」ボタンが表示されている" width="440">

<b>知っておいてください。</b> Proxy Workbench が Telegram アカウントの確認コードやパスワードを尋ねることはありません。

Telegram を使う間はアプリを起動したままにします。ブラウザーのページは閉じてもかまいません。Mac では時計の近くにあるメニューから、Windows ではスタートメニューの<b>Proxy Workbench を終了</b>からアプリを終了するまで動き続けます。アプリを起動するたびに、ここでもう一度オンにしてください。この設定はこのパソコンの Telegram だけに適用されます。

## Androidスマホで

1. [Workbench VPN](phone-android.ja.md)を開き、<b>接続</b>をタップします。
2. <b>接続しました</b>と表示されたら、その下の行を確認します。国名が表示されていますか？その場合は Telegram もサーバー経由で接続します。Telegram を開いてください。
3. <b>サーバーなし</b>と表示されていますか？ほかのサイトは開いても、Telegram は開かないことがあります。<b>国</b>をタップして国を選び、もう一度接続します。これでアプリはサーバーだけを使います。

iPhoneでは[3つの方法](phone-iphone.ja.md)から選んでください。

## 使わなくなったら

Telegram で<b>設定 → 詳細 → 接続の種類</b>を開き、<b>プロキシを無効にする</b>を選びます。この手順を忘れて Proxy Workbench を削除すると、Telegram は接続先を探し続けてつながりません。

## うまくいかないとき

- <b>Telegram が接続中のままになる。</b> アプリで<b>オフにする</b>を押してから、<b>Telegram 用にオンにする</b>、<b>Telegram で開く</b>の順にやり直します。
- <b>アプリを閉じた後、またはパソコンの再起動後に Telegram が止まる。</b> アプリを起動して同じ画面を開き、<b>Telegram 用にオンにする</b>をもう一度押します。Telegram は自動で再接続します。上記の手順でプロキシをオフにする方法もあります。
- <b>何をしてもつながらない。</b> ネットワークが Telegram の公式サイトもブロックしている可能性があります。その場合は[ボタン 1 つで接続](connect.ja.md)してください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
