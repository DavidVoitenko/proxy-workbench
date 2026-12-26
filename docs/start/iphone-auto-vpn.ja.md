---
layout: guide
lang: ja
title: "iPhone で VPN を自動起動する：知らない Wi-Fi と選んだアプリ"
description: "iPhone でショートカットやオンデマンド接続を使って VPN を自動でオンにする方法と、構成プロファイルが対応している内容を説明します。"
entrance: open
order: 14.1
---

# iPhone で VPN を自動起動する：知らない Wi-Fi と選んだアプリ

[English](iphone-auto-vpn.md)

パソコンがなくても、Apple の<b>ショートカット</b>アプリ（[Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)）と [Karing](https://apps.apple.com/app/id6472431552) を使えば、選んだアプリを開いたときや自宅 Wi-Fi から離れたときに VPN を自動でオンにできます。VPN を常につないでおくには、iOS の<b>オンデマンド接続</b>を使います（[Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)）。

## 選んだアプリと一緒に起動する

Hiddify にはアプリ外からトンネルを起動するショートカットのアクションがないため、<b>Karing</b> を使います。iOS に VPN 構成を保存させるため、先に Karing 内で 1 回手動接続してください。

1. <b>ショートカット</b>を開き、<b>オートメーション</b>タブに移動します。
2. <b>+</b> をタップして<b>アプリ</b>を選びます。
3. 対象のアプリを選び、<b>開いているとき</b>のままにして<b>すぐに実行</b>を選び、<b>次へ</b>をタップします。
4. <b>新規の空のオートメーション</b>をタップし、<b>Karing</b> を検索して VPN 切り替えアクションを追加し、<b>ON</b> をオンにします。
5. <b>完了</b>をタップします。アプリを閉じたときに VPN をオフにするには、<b>閉じているとき</b>にしてスイッチをオフにした 2 つ目のオートメーションを作ります。

iOS のバージョンによっては、Karing のショートカット切り替えで状態が更新されないことがあります。その場合は Karing 内の盾を直接タップしてください。

## 知らない Wi-Fi で起動する

ショートカットは知らない Wi-Fi すべてではなく名前付きのネットワークを条件にするため、自宅のネットワークを指定します。

1. <b>ショートカット</b>で、<b>オートメーション → + → Wi-Fi</b>を開きます（[Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)）。
2. 自宅のネットワークを選び、そこから切断されたときを指定して<b>すぐに実行</b>を選び、VPN をオンにする <b>Karing</b> のアクションを追加します。
3. 自宅のネットワークに接続したときに <b>Karing</b> をオフにする 2 つ目のオートメーションを作ります。

常に VPN に接続しておきたい場合は、<b>設定 → VPN</b> を開き、<b>Karing</b> の横の「i」をタップして<b>オンデマンド接続</b>をオンにします（または Karing 内の<b>常時接続</b>設定）。

VPN が勝手にオンになり、止めたい場合は、[VPN をオフにする・削除する方法](turn-off-vpn.ja.md)を見てください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
