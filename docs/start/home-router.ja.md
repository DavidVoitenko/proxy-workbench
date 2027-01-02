---
layout: guide
lang: ja
title: "自分の VPN サーバー用にルーターのファイルを用意する"
description: "6 種類のルーター向けの WireGuard プロファイル、または OpenClash 向けの VLESS プロファイルを作成します。オフラインでファイルを確認し、元に戻せるようにしておきます。"
entrance: open
order: 34.1
---

# 自分の VPN サーバー用にルーターのファイルを用意する

[English](home-router.md)

[自分のサーバー](own-server.ja.md)と、ルーター用の別のクライアントプロファイルが必要です。同じ WireGuard クライアントをスマホと同時に使わないでください。無料の公開リストはルーターに入れないでください。このコマンドはローカルファイルを 1 つだけ受け取り、サーバーの所有者は確認できません。

## ファイルを用意する

1. <b>まずパソコンにバックアップを保存します。</b>現在の DNS、ルート、端末ごとのルール、VPN 設定を控えてください。テスト中はルーターと有線で接続しておきます。新しいプロファイル名を使ってください。
2. Proxy Workbench をインストールした Linux または macOS で、自分用のプロファイルを非公開のローカルフォルダーに `input.conf` として保存します。上限は 16 KiB です。通常のファイルを使い、キーはコマンドラインに書かないでください。
3. 下の表の最初の列から名前を選びます。たとえば Keenetic なら次を実行します。

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. インポートする前に `router-kit/steps.txt` を開きます。プログラムはプロファイルをオフラインで確認し、権限 `0600` でインポート用ファイルを作成し、ルーター自体は変更しません。毎回新しいフォルダーを選んでください。フォルダーとバックアップは非公開にしてください。

WireGuard には、インターフェース 1 つ、ピア 1 つ、IPv4 アドレス 1 つ、`AllowedIPs = 0.0.0.0/0` を含む標準のクライアントファイルが必要です。IPv6 アドレスを含める場合は、`::/0` もあわせて入れてください。IPv4 のみのプロファイルでも、IPv6 通信がトンネルを迂回しないよう `::/0` を記載できます。スクリプト、検索ドメイン、AmneziaWG、重複するルートは拒否されます。プログラムは整理した `home.conf` を出力し、もう一度読み込んで確認します。インポート前に、お使いの機種が IPv6、DNS、追加フィールドに対応しているか確認してください。

VLESS は、[OpenClash](https://github.com/vernesong/OpenClash) と互換性のある Mihomo コアを入れた `openwrt` 向けです。入力ファイルに、TLS 証明書チェック付きまたは Reality の VLESS リンクを 1 つだけ保存します。コマンドは `home.yaml` を作成します。OpenClash では <b>Config Manage → Upload</b> を使ってください。有効化する前にルーティングと DNS 設定を確認してください。これは OpenWrt 向けの別パッケージです。表にあるほかのルーターでは、このコマンドで VLESS は使えません。

## WireGuard のインポート先

お使いの機種のメーカーガイドに従ってください。記載のクライアントやインポート項目がない場合は、ここで中止してください。

| 名前 | インポートとルーティング |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) 付きの [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client)。Network → Interfaces で `pwhome` という名前の WireGuard VPN インターフェースを追加します。Load configuration を使います。ファイアウォールゾーン、転送、Route Allowed IPs を確認してください。デフォルトルートは家全体に影響することがあります。 |
| `keenetic` | WireGuard 付きの [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html)。Other connections → WireGuard で Import from a file を選びます。[トンネル経由のインターネット接続](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html)と接続の優先順位を確認してください。 |
| `mikrotik` | `wg-import config-file` が使える [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/)。Files に `home.conf` をアップロードし、`steps.txt` のインポートコマンドを実行します。インポート後にアップロードしたファイルを削除してください。インターフェースアドレス、ルート、ファイアウォール、ソース NAT を確認します。インポートしただけでは、テレビは VPN を通りません。 |
| `asus-merlin` | WireGuard Client 付きの [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog)。VPN → VPN Client で WireGuard を選び、ファイルをインポートして VPN Director で端末ルールを設定します。 |
| `gl-inet` | [GL.iNet ファームウェア 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/)。VPN → WireGuard Client でプロファイルを手動追加し、ファイルをアップロードします。VPN Dashboard でプロファイルと端末を選びます。 |
| `fritzbox` | [VPN プロバイダーの WireGuard インポートに対応した FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/)。Internet → Permit Access → VPN (WireGuard) でネットワーク接続を追加します。リモート側の既存設定を選び、ファイルをインポートします。どの端末がこの接続を使うか確認してください。 |

## 確認と元に戻す方法

有効化する前に、DNS、IPv6、トンネルが切れたときに通信を遮断する設定を確認してください。そうしないとルーターが直接通信することがあります。可能ならまず端末 1 台から始めてください。[アドレスを確認](check-connection.ja.md)し、VPN サーバーを切ったときに新しいページが読み込まれなくなることを確かめます。

元に戻すには、新しい端末ルールを削除し、新しいプロファイルを無効化して削除してから、元のルート、ファイアウォール、DNS を復元します。OpenWrt では、`ifdown pwhome` でその名前で作成したインターフェースだけを止められます。OpenClash では、停止して以前のファイルとモードに戻してください。MikroTik では、無効化する前にインターフェース名を確認してください。フルバックアップを復元すると、その後の変更も元に戻り、ルーターが再起動します。先に `steps.txt` の個別手順を読んでください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
