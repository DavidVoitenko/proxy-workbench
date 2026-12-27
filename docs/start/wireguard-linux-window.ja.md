---
layout: guide
lang: ja
title: "Linux の画面で WireGuard を使う"
description: "Linux の Proxy Workbench の画面から WireGuard や AmneziaWG の .conf ファイルに接続します。"
entrance: expert
order: 37
---

# Linux の画面で WireGuard を使う

[English](wireguard-linux-window.md)

Linux で WireGuard の `.conf` ファイルを持っていて、手動で `wg-quick` を実行する代わりに Proxy Workbench の画面から接続したいときの手順です。

Proxy Workbench は Linux で `.conf` ファイルを使う方法を 2 つ用意しています。<b>ネット</b>画面に貼り付ける方法（WireGuard と AmneziaWG の両方に対応）と、NetworkManager に一時プロファイルを登録する方法です。

1. Linux で Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)して[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. `.conf` ファイルをテキストエディターで開き、中身をすべてコピーします（`[Interface]` と `[Peer]` の両方）。ターミナルから一度だけ読み込ませたい場合は、`proxy-workbench unblock add --file tunnel.conf` を実行して手順 3 を飛ばします。
3. <b>自分のプロキシを使う</b>を押し、入力欄に内容を貼り付けて<b>確認して接続</b>を押します。
4. <b>接続しました</b>と表示されるまで待ちます。ブラウザー以外のアプリも WireGuard 経由にしたい場合は、<b>すべての方法と設定</b>を開いて<b>パソコン全体</b>をオンにします（[VPNを通す範囲を選ぶ](whole-computer.ja.md)）。
5. 通常のインターネットに戻すときは<b>切断</b>を押します。

## NetworkManager ネイティブモード（キーを貼り付けない方法）

テキスト欄にキーを貼り付けず Linux の NetworkManager にトンネルを任せたい場合は、`PROXY_WORKBENCH_HOST_VPN=1` を付けて Desktop を起動します（NetworkManager、`nmcli`、JSON 対応の `busctl`、PyGObject が必要です）。ゲートウェイへの LAN アクセスをオフにし、<b>ゲートウェイ → 一時的な WireGuard</b>を開いて `.conf` ファイルのフルパス（権限 `0400` または `0600`）を入力します。次に<b>登録内容を確認 → プロファイルを登録</b>、<b>接続内容を確認 → VPNに接続</b>の順に押します。詳しい要件：[WireGuard profile guide](../vpn/wireguard-profile.md)（ロシア語）。

## うまくいかないとき

- <b>テキストが認識されない。</b> `[Interface]`（`PrivateKey`、`Address`）と `[Peer]`（`PublicKey`、`Endpoint`）の両方をすべてコピーしたか確認してください。
- <b>Linux で「パソコン全体」が表示されない。</b> `polkit`（`pkexec`）をインストールして Proxy Workbench を再起動します。
- <b>「一時的な WireGuard」でファイルが拒否される。</b> `chmod 600 file.conf` を実行し、ゲートウェイへの LAN アクセスをオフにして、`PreUp`/`PostUp` コマンドや AmneziaWG の項目を削除します。AmneziaWG の場合は上の<b>ネット</b>タブの手順を使ってください。
- <b>キーを秘密にしたい。</b> `.conf` ファイルやそのキーをチャットや公開の報告に絶対に送らないでください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
