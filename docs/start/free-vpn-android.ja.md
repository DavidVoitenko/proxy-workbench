---
layout: guide
lang: ja
title: "Android 向け無料 VPN（登録なし・広告なし）"
description: "Android 8 以降に Workbench VPN を APK から直接インストール。アカウント不要、広告なし、最小限の権限だけで使えます。"
entrance: open
order: 63
---

# Android 向け無料 VPN（登録なし・広告なし）

[English](free-vpn-android.md)

<b>Workbench VPN</b> は、Android 8 以降のスマートフォンやタブレット向けの無料オープンソースアプリ（GPL-3.0）です。アカウント登録も広告も不要で、パソコンを使わずタップ 1 つで接続できます。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## Android にインストールして接続する手順

1. スマートフォンで[ダウンロードページ](https://proxyworkbench.com/download.ja.html#android)を開き、`.apk` ファイルをダウンロードします。最近のスマートフォンのほとんどには `ARM64` が合います。古い端末や一部のテレビボックスには `ARMv7` が必要です。
2. ファイルを開きます。Android からブラウザーによるアプリのインストール許可を求められたら許可し、<b>インストール</b>をタップします。
3. <b>Workbench VPN</b> を起動し、<b>始める</b>、<b>接続</b>の順にタップします。無料サーバーについての案内を読んで、<b>同意して接続</b>または<b>他人のサーバーは使わない</b>を選びます。
4. Android の VPN 接続の確認画面で許可します。<b>接続しました</b>と表示されたら、使いたいサイトやアプリを開きます。
5. インストールが終わったら、Android の設定を開き、「不明なアプリ」を検索して、ブラウザーのインストール許可をオフにします。

<b>国</b>、<b>用途</b>（動画、通話、ゲーム、人工知能）、<b>秘匿</b>・<b>二重</b>保護、<b>VPN をほかの端末で使う</b>を含めた詳しい手順は、[Android スマホガイド](phone-android.ja.md)を見てください。無料サーバーは他人が運営しているため、銀行取引やパスワード入力には使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## Google Play ではなく APK で配布している理由

このアプリはストアのアカウント登録や広告を使わず、GitHub Releases に SHA-256 チェックサム付きの署名済み APK として公開しています。チャットなどではなく、必ずプロジェクトのダウンロードページから入手してください。未確認アプリに対して Android が開発者確認を求める場合は、[USB ケーブルでインストール](phone-android.ja.md#by-cable)することもできます。

## 対応する Android バージョンと必要な権限

Android 8 以降が必要です。求める権限は VPN 権限、QR コードを読み取るときだけのカメラ権限、アプリ自身の更新をインストールする権限だけです。連絡先、位置情報、ファイル、メッセージを求めることはありません（[権限の説明](android-permissions.ja.md)）。

## 銀行アプリを VPN の対象外にする方法

<b>その他 → VPN を使うアプリ</b>を開き、一覧で銀行アプリをオフにします。名前でアプリを検索でき、Android Auto、SMS/RCS、Wi-Fi 通話を VPN の対象外にすることもできます。

## うまくいかないとき

- <b>Samsung でインストールがブロックされる。</b> インストール中だけ<b>設定 → セキュリティとプライバシー</b>の<b>自動ブロッカー</b>をオフにし、完了後にオンへ戻してください。
- <b>「パッケージの解析中に問題が発生しました。」</b> <b>設定 → デバイス情報</b>を確認してください。Android 8 以降が必要です。古いスマートフォンは、パソコンから共有した VPN を使えます（[詳細](tv-console-router.ja.md)）。
- <b>「アプリに互換性がありません。」</b> ダウンロードページから `ARMv7` 版の APK（Chromebook やエミュレーターでは `x86-64` 版）を試してください。
- <b>別の VPN が動いている。</b> Android では同時に 1 つの VPN しか使えません。先にほかのアプリを切断してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
