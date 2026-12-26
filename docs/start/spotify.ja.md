---
layout: guide
lang: ja
title: "Proxy Workbench 経由で Spotify を使う"
description: "パソコンの Spotify にローカルプロキシのアドレスを入力するか、Android で Spotify を接続する方法。"
entrance: open
order: 25
---

# Proxy Workbench 経由で Spotify を使う

[English](spotify.md)

お使いのネットワークで Spotify が開かない場合や、パソコン版 Spotify アプリだけに Proxy Workbench を使わせたい場合の手順です。

## パソコンで

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>すべての方法と設定</b>を押し、<b>接続を通すサイトを選ぶ</b>を押します。
3. <b>自分で設定したプログラムだけ</b>を選んで<b>保存</b>を押します（ほかのアプリにも VPN が必要な場合は通常の VPN モードのままにします。[1 つのプログラムだけを VPN に通す](one-program.ja.md)を参照してください）。
4. 必要であれば<b>国</b>を選びます。<b>接続</b>を押します。ほかのアプリは通常の接続を保ち、元のアドレスが見えることがあります。
5. <b>詳細</b>を開き、<b>ローカルアドレス</b>（`127.0.0.1` とポート番号）をコピーします。
6. パソコン版 Spotify アプリでプロフィールメニュー → 設定を開き、プロキシ設定までスクロールして HTTP または SOCKS5 を選び、`127.0.0.1` とそのポート番号を入力して、Spotify を再起動します。

## Androidスマホで

Android 版 Spotify にはプロキシ入力欄がありません。[Workbench VPN](phone-android.ja.md)を開き、<b>国</b>で対応している国を選んで<b>接続</b>をタップします。

## Spotify のルールについて

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) では、VPN やプロキシを使うと保護エラーが発生し、無効化を求められる場合があると案内されています。アカウントの国は登録場所と支払い方法にひも付いています（[Spotify の国または地域の設定](https://support.spotify.com/us/article/country-region-settings/)）。無料の公開サーバー経由で Spotify のパスワードや支払いカードを入力しないでください（[どのくらい安全ですか？](is-it-safe.ja.md)）。

## うまくいかないとき

- Spotify にリクエストを処理できないと表示される。共有アドレスが制限されている場合は、<b>別のサーバー</b>を押すか、[自分のプロキシ](own-proxy.ja.md)を試してください。
- プロキシ欄がない、またはうまく動かない。Spotify のプロキシを「プロキシなし」または「自動検出」に戻し、Proxy Workbench を<b>すべて</b>に戻して<b>パソコン全体</b>をオンにします（[VPN を通すものを選ぶ](whole-computer.ja.md)）。
- Proxy Workbench を閉じると Spotify が使えなくなる。アプリが動いていないときは、Spotify のプロキシ設定を「自動検出」または「プロキシなし」に戻してください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
