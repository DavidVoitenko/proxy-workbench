---
layout: guide
lang: ja
title: "WhatsApp のメッセージと通話"
description: "UDP 対応 VPN で WhatsApp の通話を直す方法と、メッセージ用に公式の WhatsApp チャットプロキシを動かす方法。"
entrance: open
order: 30
---

# WhatsApp のメッセージと通話

[English](whatsapp.md)

WhatsApp のメッセージが送れない、または音声通話やビデオ通話が再接続中のまま切れる場合の手順です。

## Androidスマホでの通話とメッセージ

1. [Workbench VPN](phone-android.ja.md)を開き、<b>用途：すべて</b>をタップして<b>通話</b>を選びます。これで遅延が小さく安定した UDP 対応サーバーが選ばれます。
2. <b>接続</b>をタップし、<b>サーバーなし</b>ではなくサーバー経由で接続していることを確認します。
3. それでも通話が途切れる場合は、<b>その他</b> → <b>ゲームと通話</b>を開き、<b>ゲーム向けサーバーを探す</b>をタップして UDP の応答時間を比べます。

## パソコンでの通話とメッセージ

1. Proxy Workbench を開き、<b>ネット</b>を選んで<b>接続</b>を押し、<b>パソコン全体</b>をオンにします（[VPN を通すものを選ぶ](whole-computer.ja.md)）。
2. WhatsApp の通話には UDP と TCP のポート 3478、3480、3484 が必要です（[WhatsApp 通話 FAQ](https://faq.whatsapp.com/1318057905455179)）。ブラウザー専用のプロキシでは通話できません。

## スマホで VPN を使わないメッセージ用プロキシ

1. Docker が入った Linux パソコンで `proxy-workbench whatsapp-proxy` を使います。計画を確認し（`plan`）、イメージを検証してからプロキシを起動し（`start`）、設定手順を取得します（`guide`）（[WhatsApp プロキシガイド](../gateway/whatsapp-proxy.md)）。
2. 信頼できるネットワークで使ってください。開いたポートに届く人なら誰でもプロキシを使えます。スマホで WhatsApp の設定 → ストレージとデータ → プロキシを開き、アドレスを入力します（[WhatsApp プロキシ FAQ](https://faq.whatsapp.com/520504143274092)）。

WhatsApp 内蔵のチャットプロキシはテキストとメディアを運びますが、音声通話やビデオ通話は運びません。メッセージは引き続き WhatsApp によってエンドツーエンドで暗号化されます。

## うまくいかないとき

- 通話が再接続を繰り返す。無料サーバーには UDP を遮断したり落としたりするものがあります。<b>別のサーバー</b>を押すか、より近い国を選んでください。よく通話するなら[自分のサーバー](own-server.ja.md)のほうが安定します。
- WhatsApp Web は動くのにデスクトップアプリが動かない。<b>パソコン全体</b>がオンになっているか確認してください。
- Docker プロキシを止めたあとメッセージが止まる。WhatsApp のプロキシ設定をオフにしてください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
