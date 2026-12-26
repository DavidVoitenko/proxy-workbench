---
layout: guide
lang: ja
title: "Telegram Mini App 経由の iPhone 無料 VPN"
description: "iPhone 向けワンタップページが Safari と Telegram 内でどう動くか、なぜ VPN アプリの前に Safari が開くのか、Telegram がブロックされたときの対処法を説明します。"
entrance: open
order: 14.8
---

# Telegram Mini App 経由の iPhone 無料 VPN

[English](iphone-telegram.md)

Telegram 自体は iPhone で VPN をオンにできません。Apple が許可しているのはインストール済みのアプリだけです。また Telegram Mini App は別のアプリを直接起動することすらできません。Telegram が通常の `http` および `https` リンクしか開かせないためです。

[iPhone VPN ページ](https://proxyworkbench.com/iphone.ja.html)は、サーバーやボットのバックエンドなしで、Safari から直接開いても Telegram Mini App としても動きます。

## 接続方法

1. [iPhone VPN ページ](https://proxyworkbench.com/iphone.ja.html)を開きます（公開後は Telegram 内のプロジェクトボットからも開けます）。
2. <b>Karing</b>、<b>Hiddify</b>、または <b>Happ</b> を選び、まだ持っていない場合は App Store からインストールします。
3. 国を選ぶか（自分の国は避けます）、<b>すべての国</b>のままにします。
4. <b>Karing に追加</b>（または選んだアプリ）をタップします。
   - <b>Safari</b> では、ブラウザーがすぐにアプリを開くか確認します。
   - <b>Telegram</b> では、最初にボタンが 1 つある Safari が開きます。そこの<b>開く</b>をタップし、確認画面で許可します。
5. アプリ内でサブスクリプションの追加を確認し、接続を押します。初回は iPhone が VPN 構成の許可を求めるので、<b>許可</b>をタップしてパスコードを入力します。

各アプリの詳しいスクリーンショット付き手順やトラブル対処は、[パソコンなしでiPhoneに無料VPNを設定する](iphone-without-computer.ja.md)、[5 つの無料アプリ一覧表](iphone-apps.ja.md)、[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)をご覧ください。

## 安全とプライバシー

- 無料サーバーは他人が運営しており、あなたが開くサイトを見ることができます。パスワードを入力したり銀行を開いたりしないでください。
- <b>アプリは別の開発者が作っています。</b> App Store で開発元名を確認してください（Karing は Supernova Nebula LLC、Hiddify は Holistic Resilience、Happ は Flyfrog LLC）。
- <b>Telegram からは何も読み取りません。</b> このページは `telegram.org` から外部スクリプトを読み込みません。Telegram 内で開いたときは、起動データ（名前、アカウント ID、言語）をページアドレスから即座に取り除き、読み取ることもプロジェクトへ送信することもありません。ページやサーバー一覧を読み込む際、通常のウェブサイトと同じように GitHub に IP アドレスは見えます。

## Telegram が開かないとき

Telegram 自体がブロックされていると、Mini App は読み込めません。Safari で直接 [iPhone VPN ページ](https://proxyworkbench.com/iphone.ja.html)を開くか、無料 SOCKS5 プロキシとデスクトップ用ローカルブリッジを案内する[Telegram で使える無料プロキシ](free-telegram-proxy.ja.md)をご覧ください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
