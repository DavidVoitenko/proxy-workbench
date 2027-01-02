---
layout: guide
lang: ja
title: "iPhone で 1 つのアプリだけ VPN をオフにする"
description: "iOS で通常の VPN が 1 つのアプリを除外できない理由と、iPhone で使える現実的な代替策を紹介します。"
entrance: open
order: 14.4
---

# iPhone で 1 つのアプリだけ VPN をオフにする

[English](iphone-exclude-app.md)

iOS では通常、普通の VPN アプリから特定のアプリだけを名前で除外できません。Apple がアプリごとの VPN ルールを、MDM（端末管理）で組織が管理している端末だけに制限しているためです（[Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)）。そのため、[Hiddify](https://apps.apple.com/app/id6596777532) にも [Karing](https://apps.apple.com/app/id6472431552) にも Android のようなアプリ除外リストはありません。

## 代わりに使える方法

### 1. サイト名（ドメイン）ごとのルール

1 つのサービスが VPN を拒否する場合は、そのドメイン（たとえば銀行のドメイン）を [Karing](https://apps.apple.com/app/id6472431552) または [Streisand](https://apps.apple.com/app/id6450534064) の直接接続ルールに追加します。そのドメインへの通信は直接接続になり、ほかの通信は VPN のままです。

### 2. そのアプリを開いている間だけ VPN をオフにする

Apple の<b>ショートカット</b>アプリ（[Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)）と <b>Karing</b> で、2 つのオートメーションを作ります。

1. <b>オートメーション → + → アプリ</b>：アプリを選び、<b>開いているとき</b>と<b>すぐに実行</b>を選んで、VPN をオフにする <b>Karing</b> のアクションを追加します。
2. <b>閉じているとき</b>で <b>Karing</b> をオンに戻す 2 つ目のオートメーションを作ります。

詳しい手順は[iPhone で VPN を自動起動する](iphone-auto-vpn.ja.md)を見てください。そのアプリを開いている間は、iPhone のすべての通信が VPN なしの直接接続になります。

### 3. アプリ内の地域ルール

はじめの設定で今いる国を選びます。[Hiddify](https://apps.apple.com/app/id6596777532) では <b>Region</b>、[Karing](https://apps.apple.com/app/id6472431552) では<b>国または地域</b>（Country Or Region）です。自分でリストを作らなくても、多くの国内サイトが自動で直接接続になります。

### 4. 自宅のパソコンを経由する

iPhone を Proxy Workbench の<b>アプリなしで、この Wi-Fi 経由</b>（[手順](phone-iphone.ja.md#2-アプリなしでこのwi-fiを使う)）でつないでいる場合は、パソコンで<b>すべての方法と設定 → 接続を通すサイトを選ぶ → 次を除くすべて</b>を開き、ドメインを追加して<b>保存</b>を押します。

Android とパソコンでは、アプリ名で 1 つのアプリを除外できます（[1 つのプログラムだけ VPN を通す](one-program.ja.md)）。

## 注意点

直接接続するサイトやアプリには本当の IP アドレスが見え、開いたことはインターネットプロバイダーにも見えます。銀行、パスワード、支払いでは、見知らぬ人が運営する無料サーバーを使うより直接接続のほうが通常は安全です。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
