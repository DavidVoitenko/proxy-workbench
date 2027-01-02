---
layout: guide
lang: ja
title: "VPN Gate と無料の公開サーバー"
description: "Proxy Workbench には VPN Gate の中継サーバーは含まれていません。代わりに独自の無料サーバー一覧へ接続する方法です。"
entrance: open
order: 42
---

# VPN Gate と無料の公開サーバー

[English](vpn-gate.md)

[VPN Gate](https://www.vpngate.net/)（筑波大学のプロジェクト）のようなボランティアの無料サーバーを探している場合や、VPN Gate の `.ovpn` ファイルを Proxy Workbench で開こうとしている場合の説明です。

Proxy Workbench には VPN Gate のサーバーは<b>含まれておらず</b>、`.ovpn`、SoftEther、L2TP/IPsec、MS-SSTP のプロファイルは開けません。代わりに、独自の無料公開サーバー一覧（VLESS、VMess、Shadowsocks、Trojan、Hysteria2 など）を使います。この一覧は[公開サーバーページ](https://proxyworkbench.com/servers.ja.html)で 3 時間ごとに更新されます。

1. Proxy Workbench を開き、<b>ネット</b>へ進んで<b>接続</b>を押します。最初の 1 回だけ<b>了解して接続</b>を押して無料サーバーを許可します。
2. 日本やほかの国を選びたい場合は、<b>国</b>（Android でも<b>国</b>）を押し、国名または `JP` を入力して選びます（[国を選ぶ](choose-country.ja.md)）。
3. 今どの国が応答しているかを確認するには、[サーバーページ](https://proxyworkbench.com/servers.ja.html)を見てください。
4. VPN Gate の SoftEther、OpenVPN、L2TP/IPsec の中継サーバーを特に使いたい場合は、[vpngate.net](https://www.vpngate.net/) から直接ダウンロードし、それらのプロトコルに対応したクライアントで使ってください。

VPN Gate のボランティアの中継サーバーも、このアプリの無料公開サーバーも、見知らぬ人が運営しているため、開いたサイトを見られる可能性があります。パスワードやオンラインバンキングには絶対に使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- <b>`.ovpn` ファイルが拒否される。</b> Proxy Workbench は OpenVPN や SoftEther に対応していません。内蔵の無料サーバーを使うか、VPN Gate が推奨するクライアントで設定ファイルを開いてください。
- <b>希望の国に使えるサーバーがない。</b> <b>さらに検索</b>（Android では<b>さらに探す</b>）を押すか、今応答している近くの国を選んでください。
- <b>毎日安定したサーバーが必要。</b> 無料の公開サーバーは入れ替わるため、[自分のサーバーを用意する](own-server.ja.md)ことも検討してください。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
