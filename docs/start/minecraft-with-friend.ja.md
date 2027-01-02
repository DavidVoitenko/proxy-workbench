---
layout: guide
lang: ja
title: "友達と Minecraft を遊ぶ"
description: "友達と Minecraft を遊ぶ：Java、Bedrock、LAN。自宅のパソコンの電源を入れたままにします。CGNAT では中継が必要な場合があります。"
entrance: open
order: 34.5
---

# 友達と Minecraft を遊ぶ

[English](minecraft-with-friend.md)

LAN ワールドで遊ぶ場合は、51234 をゲーム内チャットに表示されたポート番号に置き換えてください。接続する前にワールドを開いておきます。公開サーバーについては [Minecraft サーバーが VPN やプロキシを拒否する](minecraft.ja.md) をご覧ください。

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## アプリの画面から設定する

簡単な手順は **ネット → すべての方法と設定 → ゲーム → Minecraftに友達を招待** にあります。

1. **Minecraft Java** または **Minecraft Bedrock** を選びます。必要に応じて LAN ポート（例：`51234`）と、外部から接続できる WireGuard アドレス（`host:port`）を入力します。
2. 同意にチェックを入れて **招待を作成** を押します。画面にゲーム内で入力するアドレス（`10.66.0.1:port`）、`wireguard://` リンクやクライアント用設定のコピーボタン、友達に渡す WireGuard QR コードが表示されます（リンクには秘密鍵が含まれるため、画面上には直接表示されません）。友達からはこのパソコンのアドレスが見えます。
3. ホスト用設定はこのパソコンに保管してください。先にファイアウォールで `10.66.0.0/24` からの通信にゲーム用ポートだけを許可してから、WireGuard に設定を適用します。WireGuard 自体はポートを制限しません。このルールを設定しないと、このパソコンがネットワークに公開しているものがすべて友達から見えてしまいます。友達にはリンク、QR コード、クライアント用設定のいずれかだけを安全な方法で渡してください。
4. 友達の接続状況は WireGuard アプリで確認できます。招待一覧の **友達が接続しました** という表示は、アプリ側のローカル入口を経由した接続のときだけ出ます。
5. 遊び終わったら、WireGuard でトンネルをオフにしてから **アクセスを閉じる** を押します。アプリはすべての Minecraft 招待を取り消しますが、すでに動いているトンネル自体は停止しません。保護モード（キルスイッチ、「常に自分のアドレスを隠す」、追加の保護機能、または Tor）が有効な間は常にそちらが優先され、招待はブロックされます。

**WireGuard トンネルはアプリとは別に動いています。** 有効期限が切れたあとや、画面でアクセスを閉じたあとも、WireGuard 側でトンネルをオフにするか新しいプロファイルを入れ直してください。古いプロファイルは削除するまで有効なまま残ります。ほかのポートはこのパソコンのファイアウォールで閉じる必要があるため、接続する前に設定してください。

## 1. WireGuard · UDP 51820

自宅のパソコンを起動したままにし、HOST を外部から接続できる WireGuard アドレスに置き換えます。CGNAT 環境では、既存の中継サーバー（`--endpoint` の代わりに `--relay HOST:PORT`）が必要な場合があります。プレビューでは入力内容を確認するだけで、ポートを開いたり接続できるかテストしたりはしません。アドレスを省略した場合は、このパソコン内だけで使う設定になります。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

同じ自宅パソコンとデータフォルダーで、2 分以内に CODE をプレビューで表示された確認コードに置き換えます。2 つのコマンドを順番に実行し、2 番目のコマンドが入力を待ったら使い切りの招待チケットを貼り付けます。チケットの有効期限は初期設定で 15 分です。

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

作成されたクライアント用プロファイルだけを安全な方法で相手の端末に送り、WireGuard に読み込みます。次のコマンドで作るホスト用プロファイルは自宅のパソコンに残し、接続する前に適用してファイアウォールでアクセス先を制限してください。これらのコマンドはファイルを用意するだけで、WireGuard やルーティング、ポート制限は別途設定が必要です。この直接接続は現在の VPN を経由しません。保護設定とぶつかる場合はオフのままにしてください。

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

トンネルを停止して ID を確認し、PEER_ID をその端末の ID に置き換えます。取り消しや期限切れのあとは、自宅で更新後のホスト用プロファイルを適用するか、WireGuard からその端末（ピア）を削除してください。以前読み込んだ設定は更新するまで有効なまま残ります。

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft サーバーが VPN やプロキシを拒否する](minecraft.ja.md) · [旅行先で自宅の回線を使う](home-exit.ja.md)

うまくいかないときは、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
