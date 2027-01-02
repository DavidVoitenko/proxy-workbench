---
layout: guide
lang: ja
title: "Linux 全体を 1 つのアドレス経由にする"
description: "お試し実行と確認手順付きで、Linux システム全体を 1 つのプロキシまたはサーバーアドレスに通します。"
entrance: expert
order: 36
---

# Linux 全体を 1 つのアドレス経由にする

[English](linux-whole-system.md)

ブラウザーのプロキシ設定だけでは、ターミナルのツール、バックグラウンドサービス、多くの Linux アプリが直接通信します。用意されたコマンドと確認手順で、Linux マシン全体を 1 つのアドレス経由にできます。

デスクトップ環境では、アプリを通常ユーザーとして実行します。<b>ネット → すべての方法と設定</b>で[<b>パソコン全体</b>](whole-computer.ja.md)を選んでください。ネットワークを設定する部分についてのみ、polkit を通じてシステムから許可を求められます。

下のコマンドは、`proxy-workbench` をシステムにインストールしたサーバー向けです。AppImage を root で実行しないでください。完全保護（`--device --kill-switch`）には、Linux カーネル 5.12 以降、nftables のサポート（`nf_tables`）、および `ip` コマンドが必要です。iptables のルールを手動で変更する必要はありません。自動起動には `systemd` が必要です。キーはユーザーごとに別管理なので、すべての手順で同じアカウントを使ってください（ここでは `sudo` を付けます）。

1. root 用に Mihomo コンポーネントをインストールします：`sudo proxy-workbench unblock install`。
2. アドレス（`socks5://user:pass@host:port` や `http://...` などのプロキシ、または `vless://...` や `wireguard://...` などのサーバーリンク）を保存します：`sudo proxy-workbench unblock add` を実行し、1 行貼り付けて Ctrl+D を押します。スキームなしの単純な `host:port` プロキシなら、`--kind socks5` または `--kind http` を付けてください。
3. 接続が切れても自動で戻るよう、まず 5 分間のお試しで起動します。

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH 接続中なら、アプリが SSH ポートを見つけて開けたままにします。ポートを検出できない場合は `--open-port 22` を追加します。確認できたら `--try-minutes 5` を外します（公開サーバーなら `--own` を `--auto --agree` に替えます）。
4. 2 つ目のターミナルで、状態と外から見える出口アドレスを確認します。

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. 切断は `Ctrl+C` または `sudo proxy-workbench unblock down` です。Linux の起動時に自動実行するには：

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## うまくいかないとき

- <b>別の VPN（WireGuard、Tailscale）が動いている。</b> そのトンネルを壊さないよう `--device` が停止します。先にオフにするか、直接 SSH でログインしてください。
- <b>root でキーがないと表示される。</b> `sudo` なしで `add` を実行すると通常ユーザーに保存されます。`sudo proxy-workbench unblock add` を実行してください。
- <b>外部からの接続を受けるサービスポートを開けたままにしたい。</b> `--open-port PORT` を追加します（ホスト自身の TCP のみ。Docker コンテナーはキルスイッチでブロックされたままです）。
- <b>詳しい情報。</b> [画面のない Linux サーバー](../vpn/linux-server.md)（英語）をご覧ください。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
