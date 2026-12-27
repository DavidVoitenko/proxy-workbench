---
layout: guide
lang: ja
title: "Apple 製品用に自分の IKEv2 サーバーを設定する"
description: "Apple 製品用に自分の IKEv2 サーバーを設定する · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple 製品用に自分の IKEv2 サーバーを設定する

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

ホスティングの管理画面と指紋を照合します。アドレス、SSH 鍵のパス、サーバーの公開鍵を置き換え、変更内容を確認してからインストールを承認します。

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

同じ Wi-Fi でコードを読み取ります。他の人に見せないでください。VPN 設定で接続します。手動でのみ接続するには、プロファイル作成時に `--no-always` を付けます。

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

IKEv2 サーバーから `.mobileconfig` ファイルを受け取った場合は、<b>Safari</b> で開き（ほかのブラウザーは保存するだけです）、<b>許可</b>をタップしてから 8 分以内に<b>設定 → プロファイルがダウンロード済み → インストール</b>を開きます（[Apple](https://support.apple.com/102400)）。

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone のアクセスを取り消すには、VPN を切断し、プロファイルを削除して最後のコマンドを実行します。

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone 標準の VPN：できることとできないこと](iphone-built-in-vpn.ja.md) · [サーバーを自動で切り替えるiPhone用VPN](iphone-auto-switch.ja.md)

うまくいかないときは、AIに尋ねるか、[Telegram](https://t.me/david1799)または[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)でプロジェクトにお問い合わせください。
