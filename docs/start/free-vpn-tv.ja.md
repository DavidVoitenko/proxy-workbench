---
layout: guide
lang: ja
title: "スマートテレビ・テレビボックス向け無料 VPN"
description: "Android TV、Google TV、Fire TV（Fire OS 7 以降）に Workbench VPN を直接インストールする方法と、Samsung、LG、Apple TV での現実的な選択肢を紹介します。"
entrance: open
order: 65
---

# スマートテレビ・テレビボックス向け無料 VPN

[English](free-vpn-tv.md)

Android TV、Google TV（Android 8 以降）、Fire TV（Fire OS 7 以降）では、アカウントなしで <b>Workbench VPN</b> をテレビに直接無料でインストールできます。Samsung（Tizen）、LG（webOS）、Apple TV（tvOS）、Roku にはアプリを入れられないため、HDMI ミラーリングやルーターなど、下の方法を使ってください。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## Android TV・Google TV・Fire TV にインストールする手順

1. テレビの<b>設定 → デバイス情報</b>でシステムを確認します（[メーカー別ガイド](tv-brands.ja.md)）。Android 8 以降、または Fire OS 7 以降が必要です（[Fire TV ガイド](fire-tv.ja.md)）。
2. テレビのブラウザーや Downloader で[ダウンロードページ](https://proxyworkbench.com/download.ja.html)から取得するか、USB メモリ、または Android スマホの<b>Wi-Fi で共有</b>を使って、APK（`android-arm64.apk`、拒否されたら `android-armv7.apk`）をテレビに入れます（[詳細](android-tv.ja.md)）。
3. 開発者向けオプションを有効にし（ビルド番号やデバイス名で OK を 7 回押す）、ブラウザー、Downloader、またはファイルマネージャーに不明なアプリのインストールを許可します。
4. <b>Workbench VPN</b> をインストールして開きます。フォーカスは<b>接続</b>にあるので <b>OK</b> を押し、<b>同意して接続</b>または<b>他人のサーバーは使わない</b>を選んで、Android の VPN 接続の確認画面で許可します。
5. インストールが終わったら、不明なアプリのインストール許可をオフにします。再起動後も常時オンにしたい場合は<b>その他 → 自動でオンにする</b>を使います。

無料サーバーは他人が運営しており、動画の途中で切れることもあります。重要なアカウントへのログインには使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。毎日安定して見たいなら、[自分のサーバー](own-server.ja.md)のほうが向いています。

## Samsung、LG、Apple TV にもインストールできますか？

いいえ。市販の Samsung（Tizen）、LG（webOS）、Apple TV（tvOS）、Roku、VIDAA、Titan OS モデルでは Android の APK を実行できません。パソコンからの HDMI ケーブル接続や画面全体のミラーリング、[自分のサーバーを使ったルーター](tv-console-router.ja.md)、Linux の[ホームゲートウェイ](home-gateway.ja.md)、または tvOS 17 以降の無料 App Store VPN を使ってください（[Samsung と LG](tv-samsung-lg.ja.md)、[Apple TV](apple-tv.ja.md)）。

## どの APK ファイルがテレビボックスに合いますか？

まずは `android-arm64.apk` を試してください。互換性がないと表示された場合は、同じ[ダウンロードページ](https://proxyworkbench.com/download.ja.html#android)から `android-armv7.apk` をインストールしてください。

## スマホの動画プレイヤーからキャストすると VPN が効きますか？

たいてい効きません。動画プレイヤー内のキャストや AirPlay ボタンを使うと、テレビはスマホの VPN を通さずに動画を直接読み込みます。代わりに画面全体をミラーリングするか、パソコンを HDMI でつないでください（一部の有料サービスではミラーリングがブロックされます）。

## うまくいかないとき

- <b>APK がインストールできない。</b> Android 8 以降であることを確認し、`android-armv7.apk` を試してください。
- <b>Android の VPN 確認画面が出ない。</b> 一部のテレビボックスでは、システムの VPN 確認画面が省かれています。HDMI ケーブルかルーターを使ってください。
- <b>手動プロキシ共有を止めたあと、テレビのネットが切れた。</b> テレビのネットワーク設定で手動プロキシをオフにしてください。
- <b>無料サーバーで動画が止まる・読み込みが続く。</b> 別の国に切り替えるか、[自分のサーバー](own-server.ja.md)を使ってください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
