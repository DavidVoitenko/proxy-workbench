---
layout: guide
lang: ja
title: "Windows 向け無料 VPN（登録なし・広告なし）"
description: "Windows 10 / 11 にアカウントなし・広告なしで Proxy Workbench をインストールし、ファイル検証とボタン 1 つの接続を行う手順です。"
entrance: open
order: 61
---

# Windows 向け無料 VPN（登録なし・広告なし）

[English](free-vpn-windows.md)

Proxy Workbench は、Windows 10 と 11（64 ビット）向けの無料オープンソース VPN です。アカウントも広告も書類も不要です。<b>接続</b>を押すと、ブラウザー設定を元に戻しやすいまま、動くサーバーやプロキシを探します。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## Windows で接続する手順

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html)から Windows インストーラー（またはポータブル版アーカイブ）をダウンロードし、開く前に SHA-256 チェックサムを比較します。PowerShell で `irm https://proxyworkbench.com/install.ps1 | iex` を使うこともできます（[1 コマンド導入の詳細](connect.ja.md#one-command)）。
2. ファイルを実行します。Windows に「Windows によって PC が保護されました」と表示されたら、<b>詳細情報</b>、<b>実行</b>の順にクリックします（[警告の理由](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
3. Proxy Workbench を開き、左側の<b>ネット</b>を選んで<b>接続</b>を押します。
4. 無料サーバーについての初回案内を読みます。他人が運営しており、開いたサイトが見えます。<b>わかりました、接続</b>を押すか、スキップするには<b>他人のサーバーは使わない</b>を選びます。
5. <b>接続しました</b>または<b>オン（サーバーなし）</b>と表示されるまで待ちます。ブラウザー以外のアプリにも通すには、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにします。終わったら<b>切断</b>を押します。

無料サーバーは他人のものであり、公開ページや動画には使えますが、パスワード、銀行、仕事用の書類には向きません（[安全に使えますか？](is-it-safe.ja.md)）。ソースコードは AGPL-3.0-only で公開されています。

## Windows SmartScreen の警告が出る理由

Windows 版ビルドにはまだ有料の発行元署名がないため、正規のファイルでも SmartScreen が「不明な発行元」と表示します。先にダウンロードページで SHA-256 チェックサムを確認し、スマート アプリ コントロールやウイルス対策ソフトの警告は絶対に無効にしないでください。

## Windows 7 やスマート アプリ コントロールでも使えますか？

Proxy Workbench は Windows 7 では動きません。古い PC は同じ家庭内ネットワークの新しいパソコンから接続を借りられます（[Windows 7 ガイド](windows-7.ja.md)）。スマート アプリ コントロールは未署名アプリをブロックするため、オンのままにして別のパソコンか[Android スマホ](phone-android.ja.md)を使ってください。

## Windows のアプリ 1 つだけ VPN に通せますか？

はい。<b>すべての方法と設定 → 接続を通すサイトを選ぶ → プログラム</b>で<b>これらのプログラムだけ VPN を使う</b>を選び、プログラムを追加して<b>パソコン全体、すべてのプログラム（VPN）</b>をオンにします（[詳細](one-program.ja.md)）。

## うまくいかないとき

- <b>ウイルス対策ソフトが `mihomo-` を削除する。</b> これはアプリに同梱されたオープンソースのネットワーク補助プログラムです。ウイルス対策ソフトをオフにするのではなく、[具体的な手順](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)に従ってください。
- <b>ブラウザーだけが VPN を使う。</b> [<b>パソコン全体</b>](whole-computer.ja.md)をオンにし、Windows の許可ダイアログを承認してください。
- <b>クラッシュ後にネットがつながらない。</b> Proxy Workbench をもう一度開いてプロキシ設定を戻すか、[VPN のあとにネットを直す](fix-internet.ja.md)を読んでください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
