---
layout: guide
lang: ja
title: "Roblox が開かない、または切断される"
description: "パソコンと Android スマホで Roblox を接続する方法と、VPN に関する Roblox の規約です。"
entrance: open
order: 21
---

# Roblox が開かない、または切断される

[English](roblox.md)

お使いのネットワークで、Roblox が開かない、ゲームを読み込めない、または接続が切れる場合の手順です。

## パソコンで

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>接続</b>を押し、<b>接続しました</b>と表示されるまで待ちます。
3. <b>すべての方法と設定</b>を開き、<b>パソコン全体</b>をオンにします（Roblox はブラウザーだけでなく独立したアプリです。[VPN を通す対象を選ぶ](whole-computer.ja.md)を参照）。
4. Roblox で別の国が必要な場合は、<b>国</b>を押して選びます（[国を選ぶ](choose-country.ja.md)）。
5. Roblox を起動し、ゲームに入れるか試します。

## Android スマホで

1. [Workbench VPN](phone-android.ja.md) を開き、<b>接続</b>をタップします。<b>サーバーなし</b>ではなく、サーバー経由で接続していることを確認してください。
2. <b>その他</b>、<b>ゲームと通話</b>の順にタップし、<b>ゲーム向けサーバーを探す</b>を押します（またはホーム画面で<b>用途：すべて</b> → <b>ゲーム</b>を選びます）。
3. 選ばなかったアプリが直接接続になり、本来のアドレスがサイトに見えても問題ない場合は、<b>ゲームだけVPNを使う</b>で Roblox を選びます。ほかの選択も確認し、<b>今すぐ再接続</b>が表示されたらタップします。

## Roblox の規約について

Roblox は IP アドレスを含む端末の情報からアカウントの地域を自動で判定します（[Roblox アカウントの地域](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)）。接続する前に、[Roblox 利用規約](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use)と[コミュニティ基準](https://about.roblox.com/community-standards)を確認してください。急な地域変更はセキュリティチェックやアカウント制限の原因になることがあります。無料サーバーはほかの人が運営しています。パスワードや決済情報は入力しないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- 遅延が高い、または切断される。VPN で ping が下がることはほとんどなく、ゲームがブロックされているときに役立ちます。<b>別のサーバー</b>を押してください。無料サーバーはよく変わるため、[自分のサーバー](own-server.ja.md)や[自分のプロキシ](own-proxy.ja.md)のほうが安定します。
- 「オン（サーバーなし）」と表示される。<b>国</b>で国を選ぶか、<b>常に自分のアドレスを隠す</b>をオンにしてサーバーなしの方法を飛ばします。
- ブラウザーだけが VPN を使っている。<b>パソコン全体</b>がオンになっていて、システムの許可確認を承認したか確かめてください。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
