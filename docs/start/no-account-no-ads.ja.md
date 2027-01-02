---
layout: guide
lang: ja
title: "登録・広告・身分証なしの無料 VPN"
description: "Proxy Workbench はアカウント不要、広告なし、パスポートやメール、電話番号も求めません。接続手順と確認ポイントをまとめました。"
entrance: open
order: 4.2
---

# 登録・広告・身分証なしの無料 VPN

[English](no-account-no-ads.md)

Proxy Workbench と <b>Workbench VPN</b> は登録不要、広告なしで、身分証、メールアドレス、電話番号、クレジットカード、年齢確認のどれも求めません。アプリをダウンロードして開き、<b>接続</b>を押すだけです。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## 登録なしで接続する手順

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html)からパソコン用 Proxy Workbench または Android 用 <b>Workbench VPN</b> をダウンロードします。Windows と Mac では先に SHA-256 チェックサムを検証してください（[ダウンロード時の警告](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
2. アプリをそのまま開きます。登録画面、メール入力、支払いの手順はありません。
3. <b>接続</b>を押します。無料サーバーについての初回案内を読み、<b>了解して接続</b>（Android では<b>同意して接続</b>、無料サーバーを使わない場合は<b>他人のサーバーは使わない</b>）を押します。
4. <b>接続しました</b>と表示されるまで待ちます。使い終わったら<b>切断</b>を押します。

iPhone や iPad では[パソコンなしで iPhone に無料 VPN を設定する方法](iphone-without-computer.ja.md)を見てください。デスクトップソフトを入れずにブラウザーだけで使う場合は[ブラウザー拡張機能](extension.ja.md)を見てください。

## ここでの仕組み

- <b>アカウントなし。</b> ユーザープロフィールもログインも、運営側の独自サーバーもありません。
- <b>広告・追跡なし。</b> バナー、広告ネットワーク、利用統計、自動クラッシュレポートはありません。アプリが接続するすべてのアドレスは[プライバシー](../privacy.md)に記載されています。
- <b>書類の提出なし。</b> パスポート、身分証、電話番号、メール、支払い方法を尋ねることは一切ありません。
- <b>公開コードと検証済みファイル。</b> ソースコードは公開されており（パソコンは [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE)、Android は [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)）、リリースには SHA-256 チェックサムがあります。

## 無料 VPN で確認しておきたいこと

- <b>なぜ無料なのか。</b> サーバーには費用がかかります。広告、閲覧データの販売、有料プランのどれで収益を得ているか確認してください。Proxy Workbench は自前の有料サーバー群を持たず、第三者の公開サーバー一覧を使います。
- <b>アプリの権限。</b> Android 版 <b>Workbench VPN</b> が求めるのは、VPN 権限、QR コードを読むときだけのカメラ権限、アプリ自身の更新のための許可だけです（[権限の説明](android-permissions.ja.md)）。
- <b>確実にオフにできることと自分で管理できること。</b> [VPN をきれいにオフまたは削除](turn-off-vpn.ja.md)でき、信頼できる接続が必要なときはいつでも[自分のサーバー](own-server.ja.md)へ切り替えられるオープンソースツールを選んでください。

## 広告もアカウントもないのに無料の理由は？

Proxy Workbench は、第三者のサーバーやプロキシの公開一覧、またはあなた自身のキーを使って接続するオープンソースプログラムです。有料プランも、広告ネットワークも、管理するユーザーアカウントもありません。

## 登録なしなら誰からも見えなくなりますか？

いいえ。無料サーバーの運営者には、あなたの IP アドレスと開いたサイト名が見えます。見知らぬ人のサーバーでパスワードを入力したり、オンラインバンキングを開いたり、書類を送ったりしないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## スマホでもアカウントなしで使えますか？

はい。Android 8 以降なら、ダウンロードページから <b>Workbench VPN</b> をインストールし、プロフィールを作らずタップ 1 つで接続できます（[Android ガイド](phone-android.ja.md)）。

## うまくいかないとき

- <b>未署名のアプリとして警告が表示される。</b> 開く前にダウンロードページで SHA-256 を照合してください（[詳細](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
- <b>無料サーバーが応答しなかった。</b> <b>もう一度試す</b>を押すか、別の国を試すか、[うまくいかないとき](it-does-not-work.ja.md)を読んでください。
- <b>銀行やアカウントにログインしたい。</b> 無料サーバーは他人のものです。代わりに[自分のサーバー](own-server.ja.md)を使ってください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
