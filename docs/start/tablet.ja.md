---
layout: guide
lang: ja
title: "タブレット用 VPN：Android と iPad"
description: "Android タブレット（Android 8 以降）には Workbench VPN を直接入れ、iPad では App Store の無料アプリと公開サーバー一覧を使います。"
entrance: open
order: 3.5
---

# タブレット用 VPN：Android と iPad

[English](tablet.md)

はい、タブレットでも使えます。Android タブレット（Android 8 以降）では、無料の <b>Workbench VPN</b> アプリをそのまま動かせます。iPad（iPadOS 15 以降）では、App Store の無料アプリと本プロジェクトの公開サーバー一覧を使うか、パソコンまたは Android スマホ経由で接続します。

<b>使うボタン：接続</b>

## Android タブレットの場合

Android 8 以降が必要です。アカウント登録は不要です。

1. タブレットで[ダウンロードページ](https://proxyworkbench.com/download.ja.html#android)を開き、Android 用ファイル（`.apk`）をタップします。まず `ARM64` を選び、インストールできない場合は `ARMv7` を使います（Chromebook やエミュレーターなら `x86-64`）。
2. ダウンロードしたファイルを開きます。聞かれたらブラウザーからのアプリインストールを許可し、<b>インストール</b>をタップします。
3. <b>Workbench VPN</b> を開き、<b>始める</b>、<b>接続</b>の順にタップします。
4. 見知らぬ人の無料サーバーも含めるなら<b>同意して接続</b>、使わないなら<b>他人のサーバーは使わない</b>を選びます。
5. Android の VPN 許可画面で許可します（[Google](https://support.google.com/android/answer/9089766)）。
6. <b>接続しました</b>と表示されたら、Android の設定でブラウザーの「不明なアプリのインストール」許可をオフに戻します。

Android でインストールに失敗する場合（Samsung の <b>Auto Blocker</b> を含む）、USB でのインストール、追加オプションについては、[Android スマホでブロックされたサイトを開く](phone-android.ja.md#does-not-install)を見てください。

## iPad の場合

Proxy Workbench のアプリは App Store にはありません。代わりに、本プロジェクト外で作られた無料のアプリを入れ、3 時間ごとに確認している公開サーバー一覧を追加します。

1. [App Store](https://apps.apple.com/app/id6596777532) から <b>Hiddify Proxy & VPN</b>（開発元：Holistic Resilience、iPadOS 15.5 以降）をインストールします。お住まいの地域で見つからない場合は、[App Store](https://apps.apple.com/app/id6472431552) から <b>Karing</b>（開発元：Supernova Nebula LLC、iPadOS 15.0 以降）をインストールします。
2. iPad で[サーバーページ](https://proxyworkbench.com/servers.ja.html)を開き、<b>国</b>までスクロールします。
3. Hiddify では、自分の国以外の行にある <b>Hiddify</b> をタップし、<b>Add profile?</b> → <b>OK</b> をタップして <b>Tap to connect</b> を押します。Karing では<b>リンクをコピー</b>をタップし、[iPhone と iPad のガイド](iphone-without-computer.ja.md#app-storeにhiddifyがない場合)の手順で読み込みます。
4. iPadOS から VPN 構成の確認が出たら許可し（[Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)）、<b>接続しました</b>（Connected）と表示されるのを待ちます。

iPad は[パソコン経由](phone-iphone.ja.md)や [Android スマホ経由](android-hotspot-vpn.ja.md)で接続することもできます。

## 知っておいてほしいこと

- 無料サーバーは見知らぬ人のもので、運営者には開いたサイトが見えます。普通のサイトや動画なら大丈夫ですが、パスワード、銀行、書類には使わないでください。詳しくは[安全に使えますか？](is-it-safe.ja.md)をご覧ください。
- Android 端末の間で自分のサーバーを移すには、<b>その他 → 別のスマホに移行</b>を使います（タブレットでも使えます）。
- 無料サーバーは増えたり減ったりします。毎日安定した接続が必要なら、[自分のサーバー](i-have-a-key.ja.md)か[自分のプロキシ](own-proxy.ja.md)を追加してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
