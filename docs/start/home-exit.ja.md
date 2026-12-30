---
layout: guide
lang: ja
title: "旅行先で自宅の回線を使う"
description: "自宅のパソコンの電源を入れたままにし、HOST を外部から接続できるアドレスに置き換えます。プレビューでポートは開きません。CGNAT では中継が必要な場合があります。"
entrance: open
order: 34.3
---

# 旅行先で自宅の回線を使う

[English](home-exit.md)

IPv4 は自宅を経由します。IPv6 は直接通信することがあります。自宅で転送、NAT、DNS を設定してください。

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

自宅のパソコンの電源を入れたままにし、HOST を外部から接続できるアドレスに置き換えます。プレビューでポートは開きません。CGNAT では中継が必要な場合があります。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[家全体の VPN：ゲーム機、テレビ、iPhone](home-gateway.ja.md) · [自分のサーバーを用意する](own-server.ja.md)

うまくいかないときは、AIに尋ねるか、[Telegram](https://t.me/david1799)または[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)でプロジェクトにお問い合わせください。
