---
layout: guide
lang: ja
title: "無料 VPN の選び方と正直な比較"
description: "公開サーバー一覧、大手 VPN の無料プラン、Tor、Psiphon、自分のサーバーを公式リンクとメリット・注意点つきで比較します。"
entrance: open
order: 69
---

# 無料 VPN の選び方と正直な比較

[English](which-free-vpn.md)

サーバーには費用がかかるため、すべての用途に合う無料 VPN は 1 つもありません。どの無料方式も、価格の代わりにプライバシー、制限、安定性のいずれかと引き換えになります。下の表から自分の用途に合う種類を選んでください。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

| 種類 | 強み | 制限とリスク | 向いている用途 |
| --- | --- | --- | --- |
| <b>公開サーバー</b>（Proxy Workbench、[VPN Gate](https://www.vpngate.net/)） | 無料、アカウント不要、オープンソースのクライアント（[接続](connect.ja.md)、[VPN Gate の説明](vpn-gate.ja.md)） | 他人が運営しており IP とサイト名が見える。サーバーがよく入れ替わる | ログインなしの閲覧や動画視聴 |
| <b>有名サービスの無料プラン</b>（[Proton VPN Free](https://protonvpn.com/free-vpn)、[Windscribe Free](https://windscribe.com/features/use-for-free)、[Cloudflare WARP](https://www.cloudflare.com/application/terms/)） | 公開された規約と管理サーバー。Proton Free は広告なし・オープンソースで 1 台無制限、Windscribe Free はメール登録で月 10 GB（未登録 2 GB）・10 か国対応 | VPN プランにはアカウントが必要で、端末数・容量・国の制限がある。Cloudflare WARP は国切替機能ではなく、単独利用時は実際の IP が見える | 会社を信頼できる場合の日常利用（制限内） |
| <b>[Tor](https://www.torproject.org/)</b>（[マニュアル](https://tb-manual.torproject.org/)） | 無料、オープンソース、ボランティアの多段中継により 1 台のサーバーに IP とサイトの両方が知られない。厳しいネットワークでは[ブリッジ](https://tb-manual.torproject.org/bridges/)が役立つ | 設計上遅延が大きく、ゲームや通話には不向き。サイトの確認画面（CAPTCHA）がよく出る | プライバシー重視のウェブ閲覧 |
| <b>[Psiphon](https://psiphon.ca/)</b> | 無料、オープンソース、アカウント不要。VPN、SSH、HTTP プロキシを自動で切り替える | 無料版は広告が表示され、匿名性より接続確保を重視している | 標準の VPN 方式がブロックされたときの素早い接続 |
| <b>自分のサーバー（VPS）</b>（[ガイド](buy-own-vpn.ja.md)、[設定](own-server.ja.md)） | 専用 IP で安定し、アカウントやメールにも向く。通信を見る他人はいない（ホスティング会社には契約情報と通信が見える） | 月およそ 2〜7 ドル（または 2〜7 ユーロ）かかり、簡単な設定が必要。1 サーバーにつき 1 か国 | 普段の仕事、銀行利用の安全策、大切なアカウント |

Proxy Workbench は 1 つのオープンソースアプリの中で、公開サーバー、Tor、Cloudflare WARP、自分の Psiphon、自分のサーバーを扱えます（[Tor と WARP](../vpn/tor-and-warp.md)）。

## 安全に選ぶ手順

1. 公開サイトや動画だけを見たいのか、アカウント、メール、仕事にも使うのかを決めます。
2. その用途を上の表の 1 行に合わせます。他人の公開サーバーでパスワードや銀行は使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。
3. 必ず公式サイトからダウンロードし、SHA-256 チェックサムがあれば検証してください（[ダウンロード時の警告](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
4. 接続したら [vpn-check](https://proxyworkbench.com/vpn-check.ja.html) でサイトから実際に見える情報を確認し、[プロキシ、VPN、Tor、DNS の違い](vpn-proxy-tor-dns.ja.md)を読んでください。

## 一部の無料 VPN が危険なのはなぜ？

サーバーの運営にはお金がかかります。有料プラン、助成金、広告、ボランティア中継など、どのように運営費を賄っているか説明していないサービスは、プライバシーポリシー、権限、追跡の仕組みに注意してください。

## Tor と VPN は同じものですか？

いいえ。Tor はボランティアが運営する複数の中継地点を通すため、1 つの中継地点に「あなたが誰か」と「どのサイトを開いたか」の両方が知られません。一方、通常の VPN は信頼する 1 台のサーバーを通して通信します。

## 無料 VPN より自分のサーバーを借りるほうがよいときは？

毎日同じ国を使いたいとき、動画や通話を安定させたいとき、他人の IP を共有せずにアカウントやメールを使いたいときは、自分のサーバーが向いています。

## うまくいかないとき

- <b>厳しいネットワークで何もつながらない。</b> Tor のブリッジを試すか（[詳細](../vpn/tor-and-warp.md)）、[許可されたサイトだけ開く](allowed-sites-only.ja.md)を読んでください。
- <b>サイトで CAPTCHA が何度も出る。</b> 共有アドレスでは追加確認が出やすくなります。サーバーを切り替えるか、[自分のサーバー](own-server.ja.md)を使ってください。
- <b>誰が通信を見ているかわからない。</b> [プロキシ、VPN、Tor、DNS の違い](vpn-proxy-tor-dns.ja.md)で全経路を比較してください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
