---
layout: guide
lang: ja
title: "ターミナルから Proxy Workbench を操作する"
description: "アプリの画面を開かずに、接続、状態とサイトの確認、切断を行う方法です。"
entrance: expert
order: 35
---

# ターミナルから Proxy Workbench を操作する

[English](terminal-control.md)

画面を開かずにターミナルから接続、サイトの確認、切断を行いたい場合や、すでに動いている接続を操作したい場合の手順です。

Python パッケージでは `proxy-workbench`、Windows インストーラーでは `proxy-workbench-cli` というコマンドを使います。

1. 接続用コンポーネントがなければ、最初に一度だけインストールします：`proxy-workbench unblock install`。ダウンロードがブロックされている場合は、保存済みの Mihomo アーカイブまたは `.pwopen` ファイルを `--file FILE` で指定します。
2. 必要に応じて、自分のキーやプロキシを `proxy-workbench unblock add`（行を貼り付けて Ctrl+D を押す）または `proxy-workbench unblock add --file FILE` で保存します。自動モードならこの手順は飛ばせます。
3. 接続して、このターミナルは開いたままにします。

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   確認なしで公開サーバーを許可するには `--agree` を付け、自分のキーだけを使うには `--own` を使います。`--system-proxy` を省くと、ローカルの `127.0.0.1:PORT` プロキシ（HTTP と SOCKS5）だけが開きます。`--try-minutes 5` を付けると 5 分後に自動で切断されます。
4. 2 つ目のターミナルで状態とサイトを確認します。

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   サイト名を書かないと、`check` は AI サービスをテストします。
5. 切断するには、最初のターミナルで `Ctrl+C` を押すか、別のターミナルで `proxy-workbench unblock down` を実行します。
6. スクリプトから使う場合は、`up`、`status`、`check`、`down` に `--json` を付けます。

## うまくいかないとき

- <b>コンポーネントがない（`core_missing`）。</b> 先に `proxy-workbench unblock install` を実行するか、`up` に `--archive FILE` を付けます。
- <b>キーが保存されていない。</b> `proxy-workbench unblock add` を実行するか、`up` に `--auto --agree` を付けます。
- <b>別のターミナルから接続が見えない。</b> 両方のコマンドに同じ `--data FOLDER` を指定します。
- <b>クラッシュ後にネットワーク設定が変わったままになった。</b> `proxy-workbench unblock recover` を実行します。
- <b>その他のオプション。</b> [Everything about the connection](../vpn/connection-control.md)（英語）と [A Linux server without a screen](../vpn/linux-server.md)（英語）を見てください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
