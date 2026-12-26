---
layout: guide
lang: ja
title: "Fire TV Stick：VPN アプリをインストールする"
description: "Fire OS 8 以降の Fire TV に Workbench VPN を入れ、リモコンで操作し、削除する方法です。"
entrance: open
order: 20.6
---

# Fire TV Stick：VPN アプリをインストールする

[English](fire-tv.md)

<b>使うボタン：接続</b>

## 自分の Fire TV に対応しているか

Settings → My Fire TV（または Device & Software）→ About を開き、システムバージョンを確認します。

- <b>Fire OS 8 以降：</b>アプリをインストールできます。[Amazon の一覧](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)によると、Fire TV Stick 4K（2023）、4K Max（2023）、4K Plus（2025）などが該当します。
- <b>Fire OS 7 以前：</b>アプリには Android 10 が必要なため、[Android 9 の Fire OS 7](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html) には入りません。第 3 世代 Stick、Stick Lite、初代 4K Max などが該当します。
- <b>Vega OS：</b>Android 用ファイルはインストールできません。4K Select や 2026 年発売のスティックなどが該当します。[一覧](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)で確認してください。

対応していない場合は、パソコンから HDMI ケーブルでつなぐか、[自分のサーバーを設定したルーター](tv-console-router.ja.md#上級者向けルーター)を使ってください。

## Android アプリをインストールする

1. Settings → My Fire TV → About を開き、端末名を選んで中央のボタンを 7 回押します。Developer Options が表示されます。
2. Amazon Appstore で、アドレスからファイルをダウンロードできるアプリ（Downloader など）をインストールします。
3. Developer Options で、そのアプリに[不明なアプリのインストールを許可](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html)（Apps from unknown sources または Install unknown apps）します。
4. そのアプリで[ダウンロードページ](https://proxyworkbench.com/download.ja.html)を開き、`android-armv7.apk` を取得します（[どのファイルを選ぶか](../phone/personal-vpn-android.md#which-file-to-take)）。Fire TV に拒否された場合は `android-arm64.apk` を使います。
5. インストールして <b>Workbench VPN</b> を開き、手順 3 の許可をオフに戻します。
6. <b>接続</b>を押し、<b>同意して接続</b>（見知らぬ人のサーバーを含む）または<b>他人のサーバーは使わない</b>を選び、VPN の許可画面で同意します。

見知らぬ人のサーバー経由でパスワードを入力したり、銀行を開いたりしないでください。

## Android アプリでのリモコン操作

- 十字キーで明るい枠を動かし、中央のボタンで決定、戻るボタンで前の画面に戻ります。
- 一番下の行より下を押すと、<b>ホーム</b>、<b>国</b>、<b>その他</b>に移動します。
- テレビにはカメラがないため、自分のサーバーの QR コードは読み取れません。
- Android が許可画面を表示しなかったとアプリが出す場合は、VPN を開始できません。常時オンに設定された別の VPN をオフにしてください。それでも動かない場合は、ケーブルかルーターを使います。

## アプリを削除する

<b>切断</b>を押し、Fire TV で Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) を開きます。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
