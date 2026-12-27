---
layout: guide
lang: ja
title: "Telegram で使える無料プロキシ"
description: "他人のサーバーを通さないローカル橋渡し、3 時間ごとに確認する無料 SOCKS5 プロキシ、ボタン 1 つの VPN の 3 つの方法です。"
entrance: open
order: 7.5
---

# Telegram で使える無料プロキシ

[English](free-telegram-proxy.md)

Proxy Workbench には 3 つの方法があります。他人のサーバーを通さないパソコン上のローカル橋渡し、[サーバーページ](https://proxyworkbench.com/servers.ja.html#links-proxies)やアプリの確認済み無料 SOCKS5 プロキシ、またはボタン 1 つの VPN です。

<b>使うボタン：Telegram 用にオンにする</b>

## 1. パソコン上のローカル橋渡し（他人のサーバーなし）

見知らぬ人を通さず、パソコンでメッセージを使うのに一番向いています。

1. Proxy Workbench を開き、<b>ネット</b>を選びます。
2. <b>すべての方法と設定 → 無料で使う：サーバー不要、Telegram → Telegram</b> を開きます。
3. <b>Telegram 用にオンにする</b>、<b>Telegram で開く</b>の順に押します。
4. Telegram で<b>プロキシに接続</b>（`127.0.0.1`）を押します。チャット中は Proxy Workbench を起動したままにします。

詳しい手順とあとでオフにする方法は、[Telegram を使えるようにする](telegram.ja.md)を見てください。

## 2. 確認済みの無料 SOCKS5 プロキシ

- <b>リアルタイムのページから：</b>[servers.ja.html](https://proxyworkbench.com/servers.ja.html#links-proxies) を開き、`proxies/socks5.txt` をコピーします（GitHub の確認で 3 時間ごとに更新されます。GitHub が開かない場合は<b>ミラー</b>のリンクを使ってください）。アドレスを Telegram のプロキシ設定に貼り付けます。
- <b>パソコンのアプリで：</b><b>チェック → その他の設定</b>を選び、<b>プロキシの用途</b>で <b>Telegram Webページ</b>を選んで<b>検索</b>を押します。使えるアドレス一覧は<b>コピー</b>で取得できます。または<b>ゲートウェイ</b>（`127.0.0.1:8899`）をオンにして<b>Telegram Desktopで開く</b>を押します。[使える無料プロキシを見つける](find-free-proxies.ja.md)と[プログラムに設定するアドレスは 1 つだけ](one-address.ja.md)も見てください。
- <b>Android スマホで：</b><b>Workbench VPN</b> で<b>その他 → 無料プロキシ → プロキシを探す</b>を開き、<b>SOCKS5</b> で絞り込み、アドレスをコピーして Telegram のプロキシ設定に貼り付けます。

## Telegram 用無料プロキシについて正直なこと

- <b>音声通話とビデオ通話：</b><b>Telegram Webページ</b>の確認は公開 Web ページだけで、通話はテストしません。ほとんどの無料 SOCKS5 プロキシとローカルゲートウェイは UDP を通しません。通話にはボタン 1 つで接続し、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにしてください（Android では UDP を通すサーバーで <b>Workbench VPN</b> を使います）。
- <b>使える時間が短い：</b>無料プロキシはすぐ使えなくなります。使う直前に再確認してください。
- <b>安全性：</b>無料プロキシは見知らぬ人が運営しています。Proxy Workbench が Telegram のログインコードやパスワードを尋ねることはありません（[Telegram FAQ](https://telegram.org/faq)）。メッセージはいつもどおり Telegram 自身が暗号化します。
- <b>自分のプロキシ：</b>自分の SOCKS5 や MTProto の一覧がある場合は、[個人の SOCKS5・MTProto 設定を移す](../gateway/telegram-profile.md)を見てください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
