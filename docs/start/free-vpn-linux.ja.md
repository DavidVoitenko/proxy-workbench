---
layout: guide
lang: ja
title: "Linux 向け無料 VPN（登録なし・AppImage / CLI 対応）"
description: "Linux で Proxy Workbench を AppImage、1 コマンド導入、CLI から利用。アプリ別ルールや画面のないサーバーにも対応しています。"
entrance: open
order: 64
---

# Linux 向け無料 VPN（登録なし・AppImage / CLI 対応）

[English](free-vpn-linux.md)

Proxy Workbench は、Linux のデスクトップとサーバー向けの無料オープンソース VPN（AGPL-3.0-only）です。アカウントも広告もありません。AppImage、1 コマンドインストーラー、ターミナル CLI から、ブラウザーだけ、アプリ 1 つだけ、あるいは端末全体を通せます。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## Linux にインストールして接続する手順

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html)から Linux 用 AppImage をダウンロードし、`sha256sum 'FILE'` で検証します。または 1 コマンドで導入できます：`curl -fsSL https://proxyworkbench.com/install.sh | sh`（[詳細](connect.ja.md#one-command)）。
2. AppImage を直接使う場合は `chmod u+x 'FILE'` を実行して起動します。アプリがブラウザーで開きます。
3. 左側の<b>ネット</b>を選び、<b>接続</b>を押します。
4. 無料サーバーについての初回案内を読んで、<b>わかりました、接続</b>または<b>他人のサーバーは使わない</b>を選びます。
5. システムプロキシを無視するターミナルツールやアプリを使うには、[<b>パソコン全体</b>](whole-computer.ja.md)をオンにし、`polkit`/`pkexec` の確認画面を承認します。

無料サーバーは他人が運営しています。パスワード、銀行、仕事用の鍵は通さないでください（[安全に使えますか？](is-it-safe.ja.md)）。ウィンドウ付きの WireGuard デスクトップアプリが好みなら、[ウィンドウ付きの Linux 用 WireGuard](wireguard-linux-window.ja.md)を見てください。

## 画面のない Linux サーバーでも動きますか？

はい。カーネル 5.12 以降なら、`sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` でサーバー全体を自分のアドレスに通しつつ、SSH ポートへは接続できる状態を保てます。詳しい手順と `systemd` 設定：[Linux 全体を 1 つのアドレスに通す](linux-whole-system.ja.md)。

## Linux のアプリ 1 つだけ VPN に通せますか？

はい。デスクトップアプリの<b>接続を通すサイトを選ぶ → プログラム</b>で<b>これらのプログラムだけ VPN を使う</b>を選び、<b>パソコン全体</b>をオンにします。ターミナルでは `--device --only-app /path/to/program` を指定してください（[詳細](whole-computer.ja.md#一部のプログラムだけ)）。

## Proxy Workbench をきれいに削除する方法

`curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` を実行すると、システムプロキシ設定を元に戻したあと、データを残してアプリを削除します。手動での後始末が必要な場合は[アプリの削除](remove-the-app.ja.md)を見てください。

## うまくいかないとき

- <b>「パソコン全体」のスイッチが表示されない。</b> `polkit`（ディストリビューションによっては `pkexec`）をインストールし、アプリを再起動してください。
- <b>別の VPN（WireGuard、Tailscale）が動いている。</b> `--device` は既存 VPN の上書きを拒否します。先に切断するか、ブラウザー専用モードを使ってください。
- <b>AppImage が起動しない。</b> `chmod u+x 'FILE'` とシステムの FUSE 対応を確認するか、ターミナル CLI を試してください。
- <b>無料サーバーがよく切れる。</b> 普段使いのサーバーや仕事用端末には、[自分のサーバー](own-server.ja.md)のほうが安定します。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
