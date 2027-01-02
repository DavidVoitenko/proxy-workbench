---
layout: guide
lang: ja
title: "Apple 製品用に自分の IKEv2 サーバーを設定する"
description: "自分の Linux サーバーに strongSwan IKEv2 を設定し、追加アプリなしで使える .mobileconfig VPN プロファイルをインストールする方法。"
entrance: open
order: 14.95
---

# Apple 製品用に自分の IKEv2 サーバーを設定する

[English](iphone-own-server.md)

App Store からアプリを入れずに、Apple 標準の **設定 → VPN** だけで iPhone、iPad、Mac、Apple TV の VPN を使いたいときのガイドです。1 つのコマンドで、自分の Debian または Ubuntu サーバーにシステムパッケージから strongSwan IKEv2 を入れ、`.mobileconfig` プロファイルを作成できます。

- **必要なもの：** 低コストの Linux サーバー（systemd が動く Debian または Ubuntu）、SSH 鍵での接続、ホスティングの管理画面で開けた UDP 500 番と 4500 番のポート。Let's Encrypt の証明書を使いたい場合は、サーバーに向けたドメイン名と TCP 80 番の開放も必要です。
- **証明書は 2 種類から選べます：** `--cert ca` はパソコン上に自分用の認証局を作り（秘密鍵はパソコンから出ません）、IP アドレスのみでもドメインでも使えます。`--cert letsencrypt --domain vpn.example.org` は公開の Let's Encrypt 証明書を取得し、自動更新を設定します。
- **知っておいてほしい制限：** IKEv2 には通信を偽装する仕組みがありません。VPN プロトコル（UDP 500/4500）をブロックするネットワークでは、接続中のまま止まったり切れたりすることがあります。その場合は偽装付きのサーバーを使ってください（[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)、[iPhone 標準の VPN](iphone-built-in-vpn.ja.md)）。

## 1. 内容を確認してサーバーに入れる

まずサーバーのホスト鍵を確認し、ホスティングの管理画面に出ているフィンガープリント（指紋）と照合します。

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

サーバーを変更する前に、どのような変更が行われるかを確認します。

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

strongSwan をインストールし、最初の `.mobileconfig` プロファイルを保存します（変更する前に確認を求めます）。

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Let's Encrypt を使う場合は、`--cert letsencrypt --domain vpn.example.org` を付け足します。

どのプロファイルも、すべての通信を VPN 経由で送る設定（`IncludeAllNetworks`。自宅ネットワーク内の端末にはそのままつながります）になっており、必要に応じて自動でオンになります。自宅 Wi-Fi を除外したい場合は `--except-wifi "Home"` を、手動でのみ接続したい場合は `--no-always` を付けます。

## 2. Apple 製品にプロファイルを入れる

同じ自宅の Wi-Fi 経由で QR コードとしてプロファイルを送るには、次を実行します。

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone・iPad：** リンクを **Safari** で開き（ほかのブラウザーは保存するだけです）、**許可**をタップしてから 8 分以内に **設定 → プロファイルがダウンロード済み → インストール** を開きます。VPN は **設定 → VPN** でオンにします。
- **Mac：** `.mobileconfig` ファイルを開き、**システム設定 → 一般 → デバイス管理** からインストールします。VPN は **システム設定 → ネットワーク → VPN** でオンにします。
- **Apple TV：** tvOS にはプロファイルを直接ダウンロードするブラウザーがありません。Apple Configurator または MDM のプロファイルアドレス経由で `.mobileconfig` ファイルを入れ、**設定 → 一般 → ネットワーク → VPN** でオンにします。

## 3. 端末を追加・取り消しする

端末ごとに別のログイン情報を作るため、1 台を紛失してもほかの端末には影響しません。

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

取り消しを実行するとサーバーの設定が更新され、その端末の接続だけがすぐに切断されます。

## 4. 状態を確認する・完全に削除する

strongSwan が動き、UDP 500 番と 4500 番で待ち受けているか確認します。

```sh
proxy-workbench unblock ikev2 status
```

設定、ファイアウォールと NAT のルールを削除し、転送設定を元に戻し、このコマンドで追加したパッケージだけを削除します。

```sh
proxy-workbench unblock ikev2 remove
```

各 Apple 端末で **設定 → 一般 → VPNとデバイス管理** を開き、**プロファイルを削除**をタップします。

## うまくいかないとき

- **VPN が接続中のまま止まる。** ホスティングの管理画面で UDP 500 番と 4500 番が開いているか確認します。ネットワークが IKEv2 を遮断している場合は、[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)で偽装付きのプロトコルに切り替えてください。
- **Let's Encrypt が失敗する。** ドメインがサーバーの IP アドレスを指していて、TCP 80 番が空いて開放されているか確認してください。使えない場合は `--cert ca` を選びます。
- **ダウンロードしたプロファイルが消えた。** **Safari** で開き直し、8 分以内に **設定 → プロファイルがダウンロード済み** を開いてインストールしてください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
