---
layout: guide
lang: ja
title: "Home Assistant を VPN プロキシとして使う"
description: "ローカルの Home Assistant アプリを構築し、HTTP または SOCKS5 プロキシ設定を持つ端末を自分の VLESS サーバーに接続します。"
entrance: open
order: 34.2
---

# Home Assistant を VPN プロキシとして使う

[English](home-assistant-vpn.md)

64 ビットの Intel、AMD、または ARM パソコン上で Supervisor 付きの Home Assistant OS を使っている場合に向いています。端末やアプリに、プロキシ、ユーザー名、パスワードの入力欄が必要です。このプロキシに送られた通信だけがプロキシを通ります。ほかのアプリ、DNS、UDP は直接接続されることがあります。テレビにゲートウェイと DNS の入力欄しかない場合は、[有線 Linux ゲートウェイ](home-gateway.ja.md)を使ってください。

このローカルアプリはゲートウェイと同じコンテナーイメージを使います。Supervisor が内部ネットワークを割り当てるため、Home Assistant 自体のルートや DNS は変わりません。[監視パネル](../automation/home-assistant.md)は別のアプリです。

## ローカルにインストールする

1. Proxy Workbench をインストールしたパソコンで、書き込み可能なフォルダーに移動して次のコマンドを実行します（新しいフォルダー名を指定してください）。

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

   `.dockerignore` と `translations` を含むフォルダー全体を、Samba などを使って Home Assistant の `/local_apps/pw_home`（旧 `/addons/pw_home`）にコピーします。このフォルダーにはキーを置かないでください。
2. <b>設定 → アプリ → アプリストア</b>（旧 <b>アドオン</b>）を開きます。メニューで更新を確認し、ローカルアプリの中から <b>Proxy Workbench Home</b> を見つけて<b>インストール</b>を選びます。ビルドには、お使いのバージョン用に公開されたイメージが必要です。[Supervisor の手順](https://developers.home-assistant.io/docs/apps/tutorial/)を参照してください。
3. <b>設定</b>（Configuration）を開きます。`server` に、TLS または Reality を使った自分の VLESS リンクを 1 つ貼り付け、`password` には空白を含まない 12〜255 文字の印字可能な ASCII 文字（半角の英数字や記号）で新しいランダムなパスワードを設定します。設定とバックアップには両方の秘密情報が含まれるため、アクセスを制限してください。信頼できる自宅ネットワークでのみ、`7890/tcp` のホストポートが空いていれば `7890` に設定し、`enabled` を true にして保存し、<b>開始</b>を押します。アプリは手動で起動し、起動するたびに VPN コンポーネントを新しい一時フォルダーにダウンロードします。

## アプリを 1 つ接続して確認する

クライアントで HTTP プロキシまたは SOCKS5 を選びます。Home Assistant のローカルアドレス、指定したポート、ユーザー名 `workbench`、新しいパスワードを入力します。SOCKS5 では、設定できればリモート DNS を選んでください。パスワードは暗号化されずにローカルネットワークを通ります。ポートはインターネットに公開しないでください。クライアントの直接接続への自動切り替えはオフにしてください。

そのアプリで[アドレスを確認](check-connection.ja.md)します。Home Assistant のアプリを停止し、新しいページを開いてください。開けてしまう場合は、クライアントが直接接続に切り替えていないか確認してください。

## 元に戻す

クライアントのプロキシ設定を元に戻します。アプリを停止し、`enabled` をオフにしてホストポートを空にし、保存します。使わなくなったら、秘密情報を削除するかアプリをアンインストールしてください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
