---
layout: guide
lang: ja
title: "登録・広告・身分証なしの VPN"
description: "Proxy Workbench はアカウント不要、広告なし、パスポートやメール、電話番号も求めません。無料 VPN を選ぶときの確認点です。"
entrance: open
order: 4.2
---

# 登録・広告・身分証なしの VPN

[English](no-account-no-ads.md)

Proxy Workbench と <b>Workbench VPN</b> は登録も広告も不要で、書類、メールアドレス、電話番号、銀行カード、年齢確認のどれも求めません。アプリをダウンロードして開き、<b>接続</b>を押すだけです。

<b>使うボタン：接続</b>

## ここでの仕組み

- <b>アカウントなし。</b> ユーザープロフィール、ログイン、独自のサーバーはありません。
- <b>広告・追跡なし。</b> バナー、広告ネットワーク、利用統計、自動クラッシュレポートはありません。アプリが接続するすべてのアドレスは[プライバシー](../privacy.md)に記載されています。
- <b>書類なし。</b> パスポート、身分証、電話番号、メール、支払い方法を尋ねることは一切ありません。
- <b>公開コードと検証済みファイル。</b> プログラムはオープンソースです（パソコンは [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE)、Android は [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)）。配布ファイルには SHA-256 チェックサムがあります（[ダウンロードの確認方法](../program/download-warnings.md#if-your-system-warns-about-a-download)）。

## 無料 VPN で確認しておきたいこと

1. <b>なぜ無料なのか。</b> サーバーには費用がかかります。広告、閲覧データの販売、有料プランのどれで稼いでいるかを確認してください。Proxy Workbench は自前の有料サーバー群を持たず、第三者の公開サーバー・プロキシ一覧を使います。
2. <b>アカウントなし＝見えない、ではない。</b> 無料サーバーの運営者には、あなたの IP アドレスと開いたサイト名が見えます。見知らぬ人のサーバーでパスワードを入力したり、銀行を開いたり、書類を送ったりしないでください（[安全に使えますか？](is-it-safe.ja.md)）。
3. <b>アプリの権限。</b> Android 版 <b>Workbench VPN</b> が求めるのは、VPN 権限、QR コードを読むときだけのカメラ権限、自身の更新の許可だけです。連絡先、位置情報、ファイル、メッセージは求めません（[Android ガイド](phone-android.ja.md)）。
4. <b>公開コードと確実な終了方法。</b> ソースコードを確認でき、[VPN をきれいにオフまたは削除](turn-off-vpn.ja.md)でき、信頼が必要なときにいつでも[自分のサーバー](own-server.ja.md)へ切り替えられるツールを選ぶのが安心です。

## はじめ方

- <b>パソコン：</b>[ボタン1つでブロックされたサイトを開く](connect.ja.md)。
- <b>Android スマホまたはタブレット：</b>[Androidスマホでブロックされたサイトを開く](phone-android.ja.md)または[タブレット用 VPN](tablet.ja.md)。
- <b>iPhone または iPad：</b>[パソコンなしでiPhoneに無料VPNを設定する](iphone-without-computer.ja.md)。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
