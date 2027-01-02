---
layout: guide
lang: ja
title: "Telegram を使えるようにする"
description: "アプリの起動中、サーバーやアカウント登録なしで Telegram のメッセージを使えるようにします。"
entrance: open
order: 7
---

# Telegram を使えるようにする

[English](telegram.md)

Proxy Workbench は、MTProto と SOCKS5 向けに `127.0.0.1` でローカルのウェブプロキシを起動します。自分のサーバーは不要です。プロキシは、公式のウェブ入口 `web.telegram.org`（[Telegram transports](https://core.telegram.org/mtproto/mtproto-transports)）へ TLS WebSocket を使って接続します。サーバーなしの回避機能が動いている場合は、その経路でウェブ接続を通します。

<b>誰にアドレスが見えますか？</b> このモードは Telegram に直接接続することがあります。ウェブアドレスにつながらない場合、プロキシは別の Telegram アドレスを試します。接続中の VPN を使う前に、Telegram のデータセンターへ直接接続を試すこともあります。通信事業者には接続先が見え、Telegram にはあなたの IP アドレスが見えます。アドレスを隠したい場合や通話をしたい場合は、このプロキシをオフにし、[ボタン1つでブロックされたサイトを開く](connect.ja.md)手順で VPN に接続して、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにしてください。

確認済みの SOCKS5 アドレスを使いたい場合は、[Telegramで使える無料プロキシ](free-telegram-proxy.ja.md)を見てください。ほかのアプリ向けのサーバープロキシについては、[WhatsApp](whatsapp.ja.md) や [Signal](signal.ja.md) をご覧ください。

<b>使うボタン：Telegram 用にオンにする</b>

## パソコンで

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>すべての方法と設定</b>、<b>無料で使う：サーバー不要、Telegram</b>、<b>Telegram</b>の順に押します。
3. <b>Telegram 用にオンにする</b>を押します。ボタンが<b>Telegram で開く</b>に変わったら、もう一度押します。
4. Telegram に、アドレス `127.0.0.1` のプロキシサーバーに関する小さな画面が表示されます。これは自分のパソコンです。<b>プロキシに接続</b>（Connect Proxy）を押します。
5. 数秒するとチャットが更新されます。

<img src="../assets/screenshots/open/telegram-on.ja.webp" alt="Telegram が有効で「Telegram で開く」ボタンが表示されている" width="440">

<b>知っておいてください。</b> Proxy Workbench が Telegram アカウントの確認コードやパスワードを尋ねることはありません。

Telegram を使う間はアプリを起動したままにします。ブラウザーのページは閉じてもかまいません。Mac では時計の近くにあるメニューから、Windows ではスタートメニューの<b>Proxy Workbench を終了</b>からアプリを終了するまで動き続けます。アプリを起動するたびに、ここでもう一度オンにしてください。この設定はこのパソコンの Telegram だけに適用されます。

## Android スマホで

1. [Workbench VPN](phone-android.ja.md)を開き、<b>接続</b>をタップします。
2. <b>接続しました</b>と表示されたら、その下の行を確認します。国名が表示されていますか？その場合は Telegram もサーバー経由で接続します。Telegram を開いてください。
3. <b>サーバーなし</b>と表示されていますか？ほかのサイトは開いても、Telegram は開かないことがあります。<b>国</b>をタップして国を選び、もう一度接続します。これでアプリはサーバーだけを使います。

iPhoneでは[3つの方法](phone-iphone.ja.md)から選んでください。

## 使わなくなったら

Telegram で<b>設定 → 詳細 → 接続の種類</b>を開き、<b>プロキシを無効にする</b>を選びます。この手順を忘れて Proxy Workbench を削除すると、Telegram は接続先を探し続けてつながりません。

## うまくいかないとき

- <b>あるチャットは開くのに、別のチャットが接続中のままになる。</b> Telegram は複数のアドレスを使います。次の試行を待って、新しいメッセージが届くか確認してください。届かない場合は、Telegram でプロキシを無効にして VPN を試してください。
- <b>Telegram が接続中のままになる。</b> アプリで<b>オフにする</b>を押してから、<b>Telegram 用にオンにする</b>、<b>Telegram で開く</b>の順にやり直します。
- <b>アプリを閉じた後、またはパソコンの再起動後に Telegram が止まる。</b> アプリを起動して同じ画面を開き、<b>Telegram 用にオンにする</b>をもう一度押します。Telegram は自動で再接続します。上記の手順でプロキシをオフにする方法もあります。
- <b>何をしてもつながらない。</b> ネットワークが Telegram の公式サイトもブロックしている可能性があります。その場合は[ボタン 1 つで接続](connect.ja.md)してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
