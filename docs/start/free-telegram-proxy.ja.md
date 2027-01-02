---
layout: guide
lang: ja
title: "Telegramで使える無料プロキシ"
description: "確認済みのSOCKS5またはMTProtoプロキシをTelegramで開く方法、パソコンでローカルブリッジを使う方法、VPNに接続する方法を紹介します。"
entrance: open
order: 7.5
---

# Telegramで使える無料プロキシ

[English](free-telegram-proxy.md)

## Telegramでプロキシを開く

1. [Telegram用の無料プロキシ](https://proxyworkbench.com/telegram-proxy.ja.html)を開き、一覧の確認日時を見ます。
2. 「**Telegram で開く**」を押し、アプリで「**プロキシに接続**」を押します。アプリが開かなければ「**t.me経由で開く**」を試してください。
3. 予備も保存するなら、代わりに「**1件ずつ追加**」を使います。利用できるプロキシのうち、応答の速い上位3件がボタンを押すたびに1件ずつ開きます。Telegramで承認したら、プロキシ一覧のページに戻って次の1件を追加します。同時に使えるのは1件だけです。

プロキシの運営者には、あなたのIPアドレスと接続した時刻がわかります。メッセージはTelegramが暗号化するため、運営者には読めません。ログインコードは誰にも教えないでください。

MTProtoプロキシに宣伝用のチャンネルがあると、チャット一覧に表示されます。ログイン前の確認では、宣伝用のチャンネルがあるかどうかはわかりません。気になる場合はプロキシを切り替えるか、オフにしてください。

## メッセージが届かなくなったら

Telegramのプロキシ設定で保存済みの予備を選びます。またはページに戻り、「**次へ**」を押して新しいアドレスを開き、もう一度承認します。どれも応答しなければ、ページを再読み込みして新しい一覧があるか確認するか、下のローカルブリッジを試してください。

## プロキシをオフにする、または削除する

スマートフォンでは「**設定 → データとストレージ → プロキシ設定**」、Telegram Desktopでは「**設定 → 詳細 → 接続の種類**」を開きます。

「**プロキシを使用**」をオフにするか、「**プロキシを無効にする**」を選びます。保存したアドレスを削除するには、そのメニューを開いて「**削除**」を選びます。ほかのアプリの設定は変わりません。

## 一覧の確認方法

GitHubで動くプログラムが、各SOCKS5またはMTProtoプロキシ経由でTelegramの最初のリクエストを10秒以上空けて2回送ります。ページには最大20件のアドレスと、それぞれ2回のうち遅い方の応答時間を表示します。お使いの回線では結果が異なる場合があります。確認はログイン前に終了するため、通話のテストや応答したサーバーが本物かどうかの確認は行いません。

公開リストの入手元は [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) と [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)) です。

## パソコン上のローカルブリッジ（第三者のサーバーは不要）

パソコンで見知らぬ人のサーバーを通さずにメッセージをやり取りしたいときに向いています。

1. Proxy Workbenchを開き、「**ネット**」を選びます。
2. 「**すべての方法と設定 → 無料で使う：サーバー不要、Telegram → Telegram**」を開きます。
3. 「**Telegram 用にオンにする**」、続いて「**Telegram で開く**」を押します。
4. Telegramで「**プロキシに接続**」（`127.0.0.1`）を押します。チャット中はProxy Workbenchを起動したままにしてください。

詳しい手順と後でオフにする方法は、[Telegramを使えるようにする](telegram.ja.md)をご覧ください。

## SOCKS5プロキシを探すほかの方法

以下の一覧はWebページへの接続で確認しています。Telegramで実際に使えるかは、アプリで試してください。

- **公開ページから** [servers.ja.html](https://proxyworkbench.com/servers.ja.html#links-proxies)を開き、`proxies/socks5.txt` をコピーします。GitHubでの確認により3時間ごとに更新されます。GitHubを開けないときは「**ミラー**」を使います。アドレスを1件、Telegramのプロキシ設定に貼り付けます。
- **パソコンのアプリで** 「**チェック → その他の設定**」を選び、「**プロキシの用途**」で「**Telegram Webページ**」を選んで「**検索**」を押します。「**コピー**」を押すと、使えるアドレスの一覧をコピーできます。または「**ゲートウェイ**」（`127.0.0.1:8899`）をオンにして「**Telegram Desktopで開く**」を押します。[無料プロキシを探す](find-free-proxies.ja.md)と[プログラムでひとつのアドレスを使う](one-address.ja.md)もご覧ください。
- **Androidスマートフォンで** **Workbench VPN**の「**その他 → 無料プロキシ → プロキシを探す**」を開きます。**SOCKS5**で絞り込み、アドレスをコピーしてTelegramのプロキシ設定に貼り付けます。

## Telegramで無料プロキシを使う前に

- **音声通話とビデオ通話** 「**Telegram Webページ**」で確認するのは公開Webページだけです。通話はテストしません。ほとんどの無料SOCKS5プロキシとローカルゲートウェイはUDPを通しません。通話にはボタンひとつで接続して[**パソコン全体**](whole-computer.ja.md)をオンにするか、Androidの**Workbench VPN**でUDPを通すサーバーを使ってください。
- **使える期間** 無料プロキシはすぐに使えなくなります。使う直前にもう一度確認してください。
- **安全性** 無料プロキシは見知らぬ人が運営しています。Proxy WorkbenchがTelegramのログインコードやパスワードを尋ねることはありません（[Telegramのよくある質問](https://telegram.org/faq)）。メッセージは通常どおりTelegramが暗号化します。
- **自分のプロキシ** SOCKS5またはMTProtoの一覧をお持ちなら、[個人のSOCKS5とMTProtoの設定を移す方法](../gateway/telegram-profile.md)をご覧ください。

うまくいかないときは、AIに尋ねるか、[Telegram](https://t.me/david1799)または[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)でプロジェクトにお問い合わせください。
