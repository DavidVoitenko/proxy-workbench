---
layout: guide
lang: ja
title: "Telegram から iPhone の VPN を設定する"
description: "「すべての国」のままにするか、国をひとつ選びます。sing-boxで追加を承認します。 sing-boxで新しいプロファイルを選び、VPNをオンにして「許可」をタップします。このページの「VPNを確認」をタップすると、サイトからどの国に見えるかがわかります。"
entrance: open
order: 14.8
---

# Telegram から iPhone の VPN を設定する

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Proxy Workbench の公開リストを提供する信頼できるボットに、個別チャットで `/start` を送ります。Mini App だけの場合はメニューから開くか、直接 Safari を使います。

[iPhoneで使える無料VPN](https://proxyworkbench.com/iphone.ja.html) · [サーバーを自動で切り替えるiPhone用VPN](iphone-auto-switch.ja.md) · [Telegramで使える無料プロキシ](free-telegram-proxy.ja.md)

## iPhone VPN

[Mini App · VPNを設定](https://t.me/ProxyWorkbenchBot?startapp) · `/start` → iPhone · `/iphone`

1. **1. アプリをインストール** · [App Storeからsing-boxをインストール](https://apps.apple.com/app/id6785326793)
2. **国を選択** (`/country`) → **sing-boxに追加** → Safari.
3. 「**すべての国**」のままにするか、「**国を選ぶ**」をタップします。「**sing-boxに追加**」→「**開く**」の順にタップし、プロファイルの追加を承認します。sing-boxで「**Import**」、続けて「**Create**」をタップします。
4. 初回はsing-boxで「**Install Network Extension**」→「**許可**」の順にタップし、iPhoneのパスコードを入力します。新しいプロファイルを選び、▶︎をタップします。設定ページで「**VPNを確認**」をタップします。

切断するには sing-box で VPN をオフにします。再接続される場合は、VPN 設定でオンデマンド接続もオフにします。

QR. もう一台のスマートフォンの VPN アプリでコードを読み取ります。ボットに表示されるのはリスト全体で応答した台数です。プロファイルにはその一部が入ります。

- すべての国 · `iphone.json`
- 国を選択 · `servers/CC.json`
- 確認日時 · この一覧は更新から丸一日を過ぎています。「一覧を更新」をタップし、sing-boxでもプロファイルを更新してください。

**うまくいきませんか？** サーバー一覧を更新し、別の国を選んでもう一度確認してください。 [うまくいかないときの対処](it-does-not-work.ja.md) · [パソコンなしでiPhoneに無料VPNを設定する](iphone-without-computer.ja.md)

`/iphone` · `/android` · `/desktop` · `/country` · `/proxy` · `/check` · `/help` · `/share`

## Telegram · `/start …` · `/stop`

個人用ボットには `/start` の後に半角スペースと使い切りの招待コードを付けて送ります。Telegram で届くリンクには鍵が含まれるため、転送しないでください。ボットは所有者のパソコンの電源が入っている間、最長 8 時間動作します。`/stop` で新しいリンクの受け取りを停止できます。受け取った鍵を無効にできるのは所有者だけです。

[Proxy Workbench · Telegram (EN/RU)](../../packaging/community/telegram-bot.md)

無料サーバーの運営者は見知らぬ人で、どのサイトを開いたかがわかります。接続中はパスワードを入力したり、銀行のサイトやアプリを開いたりしないでください。 これらのアプリは当プロジェクトの管理外です。このページがTelegramの名前や電話番号を読み取ることはありません。

うまくいかないときは、AIに尋ねるか、[Telegram](https://t.me/david1799)または[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)でプロジェクトにお問い合わせください。
