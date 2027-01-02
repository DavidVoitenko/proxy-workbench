---
layout: guide
lang: ja
title: "Amazon Fire タブレットで VPN を使う"
description: "Fire タブレットが Fire OS 7 以降かを確認し、Workbench VPN をインストールするか Wi-Fi プロキシを使います。"
entrance: open
order: 3.7
---

# Amazon Fire タブレットで VPN を使う

[English](amazon-fire-tablet.md)

Amazon Fire タブレットには Google Play がなく、古い Fire OS は Workbench VPN（Android アプリ）には古すぎます。

## Fire OS のバージョンを確認する

<b>設定 → デバイスオプション → システムアップデート</b>を開き、Fire OS のバージョンを確認します（[Amazon のタブレットモデル一覧](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)）。

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8)（Android 11 / API 30 ベース）は Android バージョンの要件を満たします。たとえば Fire 7（第 12 世代、2022）、Fire HD 8（第 12 世代、2022 および 2024）、Fire HD 10（第 13 世代、2023）、Fire Max 11（第 13 世代、2023）などです。
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7)（Android 9 ベース）でも使えます。
- Fire OS 6（Android 7.1 ベース）以前：Workbench VPN は Android 8 以降が必要なためインストールできません。[スマホ](share-from-phone.ja.md)や[パソコン](tv-console-router.ja.md)からの Wi-Fi プロキシ、または[ルーター](home-router.ja.md)を使ってください。

## Fire OS 7+ に Android アプリを入れる

1. タブレットの Silk ブラウザーで[ダウンロードページ](https://proxyworkbench.com/download.ja.html#android)を開き、`ARM64` の `.apk` ファイルをダウンロードします。インストールできない場合は `ARMv7` を試してください。
2. <b>設定 → セキュリティとプライバシー → 不明なソースからのアプリ</b>（または不明なアプリのインストール）を開きます。
3. Silk ブラウザー（または `.apk` を開く「ファイル」アプリ）にアプリのインストールを許可します。
4. ダウンロードした `.apk` を開き、<b>インストール</b>をタップします。
5. 手順 2 と同じ設定に戻り、許可をオフに戻します。
6. Workbench VPN を開き、<b>始める</b>、<b>接続</b>の順にタップして、VPN の確認画面を許可します。

無料サーバーは知らない人の持ち物で、どのサイトを見たかが相手に分かります。銀行やパスワードの入力には使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- <b>「パッケージの解析中に問題が発生しました。」</b> 多くの場合、タブレットが Fire OS 6 以前（Android 7.1 以前）であるか、ダウンロードが途中で止まっています。ファイルを削除し、まず Fire OS のバージョンを確認してください。
- アーキテクチャが違うというエラー。同じダウンロードページにある `ARMv7` の `.apk` を試してください。
- 不明な開発元についての警告。Amazon Appstore 以外のアプリでは通常の表示です。マルウェアやウイルスと表示された場合は中止し、セキュリティチェックはオフにしないでください。
- 別の方法が必要。[パソコン](tv-console-router.ja.md)または[Android スマホ](share-from-phone.ja.md)から Wi-Fi プロキシで VPN を共有してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
