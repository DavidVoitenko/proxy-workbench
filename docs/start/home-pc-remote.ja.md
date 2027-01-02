---
layout: guide
lang: ja
title: "外出先から自宅のパソコンに接続する"
description: "外出先から自宅のパソコンに接続する：Moonlight、Steam Link、TCP。自宅のパソコンの電源を入れたままにします。CGNAT では中継が必要な場合があります。"
entrance: open
order: 34.4
---

# 外出先から自宅のパソコンに接続する

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

自宅のパソコンの電源を入れたままにし、HOST を外部から接続できるアドレスに置き換えます。プレビューでポートは開きません。CGNAT では中継が必要な場合があります。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

同じパソコンで 2 分以内に CODE を確認コードに置き換えます。2 番目のコマンドが入力を待ったら、使い切りの招待コードを入力します。

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

クライアント用プロファイルだけを安全に相手の端末へ渡します。次のプロファイルは自宅で適用します。両側で WireGuard とファイアウォールを設定します。直接接続は VPN を経由しません。

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

トンネルを停止し、PEER_ID を端末の ID に置き換えます。取り消しや期限切れの後は自宅で新しいプロファイルを適用します。

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[旅行先で自宅の回線を使う](home-exit.ja.md) · [友達と Minecraft を遊ぶ](minecraft-with-friend.ja.md)

うまくいかないときは、AIに尋ねるか、[Telegram](https://t.me/david1799)または[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)でプロジェクトにお問い合わせください。
