---
layout: guide
lang: ja
title: "Linux 向け無料 VPN（登録なし・AppImage / CLI 対応）"
description: "FUSE なしで AppImage を起動する方法、pipx での導入、Wayland のトレイアイコン表示、GNOME と KDE Plasma でプロキシ設定を元に戻す手順を解説します。"
entrance: open
order: 64
---

# Linux 向け無料 VPN（登録なし・AppImage / CLI 対応）

[English](free-vpn-linux.md)

Proxy Workbench はアカウント登録もインストールもなしで動かせます。Ubuntu、Debian、Fedora、Arch Linux、Linux Mint、openSUSE では、まず AppImage から始められます。操作画面を開くのに必要なのはブラウザーだけです。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## FUSE なしで AppImage を起動する

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html)でお使いの CPU に合うファイルを選びます。確認するには `uname -m` を実行してください。`x86_64` なら x86_64、`aarch64` なら ARM64 を選びます。
2. 自分が所有していて書き込みできるフォルダーに保存します。以下の例ではファイル名を `Workbench.AppImage` としています。`sha256sum Workbench.AppImage` の結果を、ダウンロードページに掲載されているチェックサムと比較してください。
3. そのフォルダーでターミナルを開き、通常のユーザー権限で次のコマンドを実行します。

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

最初のコマンドが必要なのは初回だけです。2 つ目のコマンドは、その回の起動用にプログラムを展開して実行します。FUSE が使える環境なら、ファイルをそのまま開けます。データは同じ場所の `Workbench.AppImage.profile` に保存されます。移動するときは、2 つとも名前を変えずに一緒に動かしてください。

インストールして使いたい場合は、[1 コマンドインストーラー](connect.ja.md#one-command)を試してください。Python 3.11 以降と pipx がある環境では、`pipx install proxy-workbench` を実行したあと `proxy-workbench` で起動できます。

## 接続して設定を元に戻す

1. <b>GNOME</b> では通常どおりアプリを起動します。GNOME の設定を変更できる通常アカウントを使ってください。AppImage の利用には `gsettings` と `gdbus` コマンドが必要です。
2. <b>KDE Plasma</b> では、既定でシステムプロキシはオフになっています。有効にするにはアプリを完全に終了し、下のコマンドで起動してください。pipx で入れた場合は `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench` を使います。

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. <b>ネット</b>を開いて<b>接続</b>を押します。警告を読んでください。自分のサーバーだけを使うには、<b>他人のサーバーは使わない</b>を選びます。無料サーバーの運営者には、接続先や暗号化されていない通信内容が見えます。[リスクについて読む](is-it-safe.ja.md)。
4. <b>切断</b>を押すと元の設定に戻ります。KDE でこの機能をオフのままにしたい場合は、次回起動時に `PROXY_WORKBENCH_SYSTEM_PROXY=1` を付けずに起動してください。

システムプロキシが効くのは、デスクトップの HTTP・HTTPS 設定に従うアプリだけです。サイトの例外設定はそのまま残ります。ほかのアプリや DNS の問い合わせは直接通信する場合があります。KDE では、プロキシ設定や管理者ポリシーが置かれていない通常の `~/.config` フォルダーが必要です。古いアドレスを使い続けているアプリがあれば再起動してください。

アプリが異常終了しても、別のプロセスが設定の復元を試みます。警告が残っている場合は、同じアカウントで同じ実行ファイルを開き直してください。<b>ゲートウェイ</b>経由で接続していた場合は、表示されていれば<b>復旧を確認</b>を選び、続けて<b>以前の設定を復元</b>を選びます。手動で加えた変更は保持されるため、デスクトップのネットワーク設定で確認してください。

## パソコン全体モードとスリープ

ターミナルツールや独自設定を持つアプリも通すには、<b>ネット → すべての方法と設定</b> → [<b>パソコン全体</b>](whole-computer.ja.md)を開き、システムの確認画面を許可します。`pkexec` と polkit の確認画面が必要です。デスクトップアプリは通常ユーザーで起動してください。別の VPN が入っている場合は、切り替える前にその状態を確認してください。

スリープからの復帰後や Wi-Fi を切り替えたあとは、接続状態を確認してください。途切れたときに保護なしで通信しないよう、あらかじめ<b>接続が切れたら通信しない</b>を有効にしておくと安心です。画面のないサーバーでは、まず[5 分間の試験接続](linux-whole-system.ja.md)から始めてください。WireGuard の設定ファイルを使う場合は、[ウィンドウ付きの Linux 用 WireGuard](wireguard-linux-window.ja.md)を見てください。

## アプリ 1 つだけ VPN に通す

経路設定で<b>プログラム → これらのプログラムだけ VPN を使う</b>を選び、プログラムのファイルを追加して<b>パソコン全体</b>を有効にします。ターミナルでは `--device --only-app /path/to/program` を指定してください。ほかのアプリとその DNS 問い合わせは直接通信します。[アプリの選び方を読む](whole-computer.ja.md#一部のプログラムだけ)。

## Wayland でトレイアイコンを表示する

トレイアイコンを使いたい場合は、`pipx install --system-site-packages 'proxy-workbench[tray]'` でインストールします。これによりシステムの Python ライブラリを利用できます。GTK 3、PyGObject、AppIndicator、および StatusNotifier に対応したパネルが必要です。<b>使い方</b>で<b>システムトレイアイコンを表示</b>を選び、<b>適用</b>を押してください。パネルがない環境では、同じファイルまたはコマンドから操作画面をもう一度開きます。

## 更新または削除する

- 更新する前に切断してアプリを終了し、AppImage とその `.profile` フォルダーを一緒にバックアップしてください。別のフォルダーで更新する場合は、[新旧の両方を確認するコマンド](../program/portable.md#manage-a-linux-appimage-without-a-python-installation)を使います。通常の pipx インストールでは `pipx upgrade proxy-workbench` を実行します。
- 削除する前に、[パソコンの設定を元に戻して](remove-the-app.ja.md)ください。そのあと AppImage を削除するか、`pipx uninstall proxy-workbench` を実行します。1 コマンドインストーラーを使った場合は `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` を実行してください。データは別で残すこともできます。

## うまくいかないとき

- <b>AppImage が開かない。</b> アプリを置いたフォルダーと一時フォルダーの両方で、空き容量と実行権限を確認してください。オフラインで確認するには `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0` を実行します。
- <b>サイト名（ドメイン）の接続だけ失敗する。</b> どのサービスが DNS を担当しているか確認してください。systemd-resolved なら `resolvectl status`、NetworkManager なら `nmcli device show` を使います。これらは状態を表示するだけのコマンドです。出力全体は他人に共有しないでください。
- <b>無料サーバーがよく切れる。</b> 普段使いには[自分のサーバー](own-server.ja.md)を接続できます。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
