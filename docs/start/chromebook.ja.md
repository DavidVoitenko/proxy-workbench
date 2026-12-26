---
layout: guide
lang: ja
title: "Chromebook で VPN を使う：プロキシまたは Android アプリ"
description: "スマホやパソコンのプロキシ経由で Chromebook を接続するか、管理されていない端末に Linux と ADB で Workbench VPN を入れます。"
entrance: open
order: 3.6
---

# Chromebook で VPN を使う：プロキシまたは Android アプリ

[English](chromebook.md)

Chromebook で VPN を使いたいものの、ChromeOS では Android スマホのように `.apk` ファイルをタップするだけではインストールできません。

## いちばん簡単な方法：スマホまたはパソコンのプロキシ

Linux や開発者向けの設定は不要です（[ChromeOS の Wi-Fi 設定](https://support.google.com/chromebook/answer/1047420)）。

1. 同じ Wi-Fi（ゲスト用ネットワークではないもの）につないだ [Android スマホ](share-from-phone.ja.md)または[パソコン](tv-console-router.ja.md)で共有を始めます。
2. Chromebook の右下の時刻 → <b>設定 → ネットワーク → Wi-Fi → 自分のネットワーク名</b>をクリックします。
3. <b>プロキシ</b>を開き、<b>手動プロキシ構成</b>を選んで<b>すべてのプロトコルで同じプロキシを使用する</b>をオンにします（案内があれば `/proxy.pac` のリンクを貼り付けてもかまいません）。
4. Android スマホまたはパソコンに表示された<b>アドレス</b>と<b>ポート</b>を入力し、ログイン名とパスワードは空欄のままにします。
5. 適当なサイトを開き、Android スマホで<b>許可</b>（パソコンでは<b>はい、許可</b>）をタップします。

使い終わったら、プロキシを<b>直接インターネット接続</b>に戻してください。戻さないと Chromebook がインターネットにつながらなくなります。プロキシを使うアプリだけが経由します。

## Linux と ADB で Android アプリを入れる

[Android アプリ](https://support.google.com/chromebook/answer/7021273)と [Linux](https://support.google.com/chromebook/answer/9145439) に対応した個人用の Chromebook（管理対象外）では、[ADB デバッグ](https://chromeos.dev/en/android-environment/deploying-apps)で Workbench VPN をインストールできます。

ADB を有効にする前に、ローカルのファイルをバックアップしてください。あとからオフにするとき、初期化（Powerwash）が必要になる場合があります。

1. <b>設定 → デベロッパー → Linux 開発環境</b>を開き、<b>オンにする</b>を選びます。
2. <b>Linux 開発環境</b>の中で<b>Android アプリの開発</b>を開き、<b>ADB デバッグ</b>をオンにします。Chromebook が再起動します。
3. [ダウンロードページ](https://proxyworkbench.com/download.ja.html#android)から `.apk` をダウンロードします。Intel/AMD の Chromebook は `x86-64`、ARM の Chromebook は `ARM64` を選び、<b>Linux ファイル</b>に保存します。
4. Linux ターミナルで必要に応じて `adb` パッケージをインストールします。`adb connect arc` を実行して確認画面を承認し、`adb install filename.apk` を実行します。
5. ランチャーから Workbench VPN を開き、<b>始める</b>、<b>接続</b>の順にタップします。

学校や職場の Chromebook では、プロキシの変更も ADB もブロックされていることがよくあります。

## うまくいかないとき

- ADB の項目がない、またはグレーアウトしている。学校や職場で管理されている Chromebook ではローカル ADB が無効になっています。使えるならプロキシの方法か、[自分のサーバーを入れたルーター](home-router.ja.md)を使ってください。
- アプリをインストールできない。プロセッサー（`x86-64` または `ARM64`）に合ったファイルか確認してください。
- プライバシーの注意。知らない人の無料サーバー経由でパスワードを入力したり、銀行を開いたりしないでください（[安全に使えますか？](is-it-safe.ja.md)）。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
