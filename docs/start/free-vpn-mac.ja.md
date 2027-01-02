---
layout: guide
lang: ja
title: "Mac 向け無料 VPN（登録なし・Apple Silicon / Intel）"
description: "macOS（Apple Silicon と Intel）で Proxy Workbench をアカウントなし・広告なしで利用。Safari や Mac 全体モードにも対応しています。"
entrance: open
order: 62
---

# Mac 向け無料 VPN（登録なし・Apple Silicon / Intel）

[English](free-vpn-mac.md)

Proxy Workbench は、macOS（Apple Silicon と Intel）向けの無料オープンソース VPN です。アカウントも広告も登録も不要です。既定で macOS のシステムプロキシを設定するため、Safari などのブラウザーですぐに使え、切断すると元の設定に戻します。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## Mac で接続する手順

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html)から Mac 用の `.dmg` ファイルをダウンロードし（またはターミナルで `curl -fsSL https://proxyworkbench.com/install.sh | sh`）、先に SHA-256 チェックサムを確認します。
2. ディスクイメージを開き、Proxy Workbench を<b>アプリケーション</b>にドラッグします。
3. アプリを起動します。macOS にアプリを検証できなかったと表示されたら、<b>完了</b>をクリックし、<b>システム設定 → プライバシーとセキュリティ → セキュリティ</b>を開いて<b>このまま開く</b>をクリックします（[詳細](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
4. 左側の<b>ネット</b>を選び、<b>接続</b>を押します。プロキシ設定の変更で macOS の管理者パスワードを求められたら入力します。
5. <b>接続しました</b>または<b>オン（サーバーなし）</b>と表示されるまで待ちます。切断はアプリ画面か、時計の横のメニューバーアイコンから行えます。

無料サーバーは他人が運営しているため、オンラインバンキングや仕事用の書類を開いたり、パスワードを入力したりしないでください（[安全に使えますか？](is-it-safe.ja.md)）。システムプロキシを無視するアプリには、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにしてください。

## 「検証できませんでした」と表示される理由

Mac 版ビルドにはまだ有料の Apple Developer 署名がないため、正規のファイルでも Gatekeeper が警告を出します。これはマルウェアが見つかったという意味ではありません。<b>このまま開く</b>を使う前に、ダウンロードページで SHA-256 チェックサムを確認してください。

## Safari でも使えますか？

はい。既定の<b>ブラウザーとほとんどのプログラム</b>モードでは、Proxy Workbench が macOS の HTTP と HTTPS のプロキシ設定を更新するため、Safari でも拡張機能なしで使えます（[Mac の Safari ガイド](safari-mac.ja.md)）。

## Mac で特定のアプリだけ VPN に通せますか？

いいえ。macOS はどのプログラムが接続を開いたかを確実にアプリへ伝えないため、Mac ではアプリごとの一覧が非表示になっています。代わりに<b>接続を通すサイトを選ぶ</b>で<b>次を除くすべて</b>または<b>自分のリストのサイトだけ</b>を使ってください（[詳細](whole-computer.ja.md#一部のサイトだけ)）。

## うまくいかないとき

- <b>Safari でまだ元の国が表示される。</b> macOS の設定で iCloud プライベートリレーを一時停止するか、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにしてください（[Safari ガイド](safari-mac.ja.md)）。
- <b>「このまま開く」ボタンが表示されない。</b> 先に一度アプリを起動して macOS に履歴を記録させてください。ボタンは約 1 時間表示されます。
- <b>「完了」ボタンがない。</b> macOS 14 以前をお使いです。<b>キャンセル</b>をクリックし、Control キーを押しながら<b>アプリケーション</b>内のアプリをクリックして<b>開く</b>を選び、もう一度<b>開く</b>をクリックします。
- <b>別の VPN が動いている。</b> 先に別の VPN を切断するか、[接続したのに何も開かない](connected-but-nothing-opens.ja.md)を確認してください。
- <b>クラッシュ後にネットがつながらない。</b> Proxy Workbench をもう一度開いてプロキシ設定を戻すか、[VPN のあとにネットを直す](fix-internet.ja.md)に従ってください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
