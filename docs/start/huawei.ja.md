---
layout: guide
lang: ja
title: "Huawei のスマホやタブレットで VPN を使う"
description: "お使いの Huawei 端末が EMUI/HarmonyOS 2 から 4 か HarmonyOS NEXT（5+）かを確認し、Workbench VPN を入れるかプロキシを使います。"
entrance: open
order: 2.3
---

# Huawei のスマホやタブレットで VPN を使う

[English](huawei.md)

Huawei 端末で Workbench VPN を使いたいものの、`.apk` ファイルが入るのか、それともパソコンのプロキシが必要なのか分かりにくいときの手順です。

## Android 互換性を確認する

設定 → 端末情報 を確認してください（[Huawei サポート](https://consumer.huawei.com/en/support/) と [Huawei Developers](https://developer.huawei.com/consumer/en/) も参照）：

| システムバージョン | Workbench VPN は動きますか？ | 対処方法 |
| --- | --- | --- |
| EMUI 10 から 14 | 端末が Android 10 以降に対応している場合 | 下の手順で Workbench VPN を直接インストール |
| Android アプリ対応の HarmonyOS 2 から 4 | 端末が Android 10 以降に対応している場合 | 下の手順で Workbench VPN を直接インストール |
| EMUI 9 以前（Android 9 以前） | いいえ | [パソコン](tv-console-router.ja.md#old-phone)または[別のスマホ](share-from-phone.ja.md)から Wi-Fi プロキシを使う |
| HarmonyOS NEXT / HarmonyOS 5+ | いいえ | Android の `.apk` ファイルは動きません。[パソコン](tv-console-router.ja.md)、[別のスマホ](share-from-phone.ja.md)、または[ルーター](home-router.ja.md)のプロキシを使う |

## EMUI 10 以降または HarmonyOS 2 から 4（Android）にインストールする

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html#android)を開き、`ARM64` の `.apk` ファイルをダウンロードします。
2. 設定 → セキュリティ（または セキュリティとプライバシー）→ その他の設定 → 外部ソースからアプリをインストール を開き、ブラウザーを許可します。
3. ダウンロードした `.apk` を開きます。HarmonyOS App Guard が AppGallery 以外のアプリだと警告した場合は、公式ページからダウンロードして SHA-256 を確認できたときだけ進んでください。
4. Workbench VPN を開き、<b>始める</b>、<b>接続</b>の順にタップし、VPN の確認画面に同意します。
5. 手順 2 の外部ソースの許可をオフに戻します。必要に応じて、設定 → 電池 → アプリ起動 を開き、Workbench VPN を見つけて自動管理をオフにし、バックグラウンドでの実行をオンのままにすると、スマホが VPN を終了しにくくなります。

無料サーバーはほかの人のものなので、どのサイトを開いたかが見られます。銀行やパスワードの入力には使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- ファイルが開けない、または非対応と表示される。端末が HarmonyOS NEXT（5+）または EMUI 9 以前の可能性があります。[パソコン](tv-console-router.ja.md)や [Android スマホ](share-from-phone.ja.md)の Wi-Fi プロキシ、または[自分のサーバーを使ったルーター](home-router.ja.md)を使ってください。
- マルウェアやウイルスと警告される。すぐに中止し、警告を回避しないでください。ダウンロードページでファイルの SHA-256 を確認してください。
- 画面が消えると VPN が切れる。手順 5 の電池のアプリ起動設定を確認してください。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
