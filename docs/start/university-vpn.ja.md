---
layout: guide
lang: ja
title: "大学の VPN と Proxy Workbench を併用する"
description: "学習サイトには大学の VPN を使ったまま、ほかのサイトは Proxy Workbench で開きます。"
entrance: open
order: 38
---

# 大学の VPN と Proxy Workbench を併用する

[English](university-vpn.md)

学内ポータルや図書館の電子ジャーナル用に大学の VPN をつないだまま、2 つの VPN が干渉しないようにほかのサイトを Proxy Workbench で開く方法です。

1. まず大学のネットワークの利用ルールを確認します（[職場で Proxy Workbench を使えますか？](use-at-work.ja.md)）。いつもどおり大学の VPN に接続してください。
2. Proxy Workbench を開き、<b>ネット → すべての方法と設定 → 接続を通すサイトを選ぶ</b>へ進みます。
3. <b>ブラウザーとほとんどのプログラム</b>を選び、<b>パソコン全体</b>はオフのままにします。これで Proxy Workbench はシステムプロキシを使い、大学の VPN 接続には影響しません。
4. <b>次を除くすべて</b>を選び、大学のドメイン（ポータル、メール、図書館など）を 1 行に 1 つずつ入力して<b>保存</b>を押します。これらのサイトは大学の VPN を直接通ります。
5. <b>ネット</b>に戻って<b>接続</b>を押します。<b>パソコン全体</b>を試して競合が起きた場合は<b>ブラウザーだけ接続</b>を押します。別の VPN についての警告が表示されたら<b>仕事で使うサイトを指定</b>を押して一覧を見直してください。

サイトの例外設定を使う間は、<b>常に自分のアドレスを隠す</b>をオフにしておきます。オンになっていると例外は無視されます。

大学のアカウントでのログインや試験、学内専用サービスには、他人の無料サーバーを使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。Windows と Linux では<b>VPNを経由しないアプリ</b>で特定のデスクトップアプリも除外できます（[VPNを使うアプリを1つにする](one-program.ja.md)）。macOS では上のサイト一覧を使ってください。

## うまくいかないとき

- <b>学内ポータルで再ログインを求められたり、アドレスが拒否されたりする。</b> 大学のサブドメインをすべて<b>次を除くすべて</b>に追加して保存し、ページを再読み込みします。
- <b>大学の VPN がローカルプロキシの変更をブロックしている。</b> 大学の IT サポート窓口に相談してください。大学側で管理されているネットワーク設定を無理に変えようとしないでください。
- <b>それでも競合する。</b> [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)（英語）または[接続済みなのに何も開かない](connected-but-nothing-opens.ja.md)を確認してください。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
