---
layout: guide
lang: ja
title: "別の VPN アプリから移行する"
description: "対応しているサーバーリンク、サブスクリプション、サイト例外を Proxy Workbench に移します。"
entrance: both
order: 4.5
---

# 別の VPN アプリから移行する

[English](move-from-another-app.md)

別の VPN やプロキシアプリから Proxy Workbench に乗り換え、接続を切らさずにサーバーやサイト一覧を移したい場合の手順です。

<b>移行できるもの：</b>リンク（`vless://`、`vmess://`、Outline を含む `ss://`、`trojan://`、`hysteria2://`、`tuic://`、`anytls://`、`wireguard://`、AmneziaVPN の `vpn://`）、`https://` サブスクリプション、Clash/Mihomo YAML、sing-box JSON、Xray/V2Ray JSON、SIP008 JSON、WireGuard/AmneziaWG `.conf`、Base64 リスト、`.pwopen`。

<b>移行できないもの：</b>OpenVPN（`.ovpn`）、IKEv2、SoftEther、およびメールとパスワードでのログインしかできない閉じた有料 VPN アプリ。プロバイダーの管理画面で WireGuard `.conf` ファイルが配布されている場合は、代わりにそのファイルをインポートできます。

1. 元のアプリ（Hiddify、v2rayN、Nekobox、Clash、Outline、WireGuard、AmneziaVPN など）でサーバーリンクやサブスクリプション URL をコピーするか、設定ファイルを書き出します。キーは秘密にしてください。
2. 2 つのアプリが干渉しないよう、元の VPN アプリを切断して終了します（[VPN をオフにする・削除する方法](turn-off-vpn.ja.md)）。
3. Proxy Workbench を開き、<b>ネット</b>へ移動して<b>自分のプロキシを使う</b>を押します。
4. リンクまたは `https://` サブスクリプションを貼り付けるか、<b>ほかに使えるもの → ファイルを開く</b>を押して `.conf`、YAML、JSON ファイルを読み込みます。Android では<b>その他 → 自分のサーバーまたはプロキシ</b>を開き、貼り付けるか、<b>QR コードを読み取る</b>か、<b>ファイルを開く</b>をタップします。
5. <b>確認して接続</b>を押します。直接アクセスするサイト例外（銀行など）がある場合は、<b>すべての方法と設定 → 接続を通すサイトを選ぶ → 次を除くすべて</b>から追加してください（[VPNを通す範囲を選ぶ](whole-computer.ja.md)）。

## うまくいかないとき

- <b>アプリがファイルを認識しない。</b> `.ovpn`、IKEv2、SoftEther の設定はエンジン非対応です。プロバイダーが VLESS、Shadowsocks、WireGuard 形式を提供しているか確認してください。
- <b>どのサーバーも応答しない。</b> 元の VPN が完全にオフになっていること、キーの有効期限が切れていないことを確認してください（[自分のサーバーに接続する](i-have-a-key.ja.md)）。
- <b>Proxy Workbench 自体を別のパソコンへ移す場合。</b> 代わりに[新しいパソコンに移す](new-computer.ja.md)をご覧ください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
