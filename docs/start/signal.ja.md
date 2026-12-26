---
layout: guide
lang: ja
title: "Signal のメッセージ、通話、TLS プロキシ"
description: "VPN 経由で Signal のメッセージや通話を使う方法と、Signal の TLS プロキシリンクを入力する方法。"
entrance: open
order: 31
---

# Signal のメッセージ、通話、TLS プロキシ

[English](signal.md)

お使いのネットワークで、Signal のメッセージが送信できない、または音声通話やビデオ通話がつながらない場合の手順です。

## 対処方法

1. まず、お使いの端末で利用できる場合は、Signal に内蔵されている検閲回避機能を試してください（Signal の設定 → プライバシー → 詳細 → 検閲回避）。
2. パソコンでは Proxy Workbench を開き、<b>ネット</b>を選んで<b>接続</b>を押し、<b>パソコン全体</b>をオンにします（[VPN を通すものを選ぶ](whole-computer.ja.md)）。これで Signal Desktop と UDP の通話通信が VPN を通ります。
3. スマホでは、信頼できる人から受け取った Signal プロキシのリンク（`https://signal.tube/#...`）を開き、Signal 内で確認します（[Signal プロキシのサポート](https://support.signal.org/hc/articles/360056058012-Proxy-Support)）。
4. 自分のサーバーで TLS プロキシを動かす場合は、公式の [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) ガイドに従ってください。Proxy Workbench は Signal の TLS プロキシを自動設定しません。

## Androidスマホで

1. [Workbench VPN](phone-android.ja.md)を開き、<b>用途：すべて</b>をタップして<b>通話</b>を選びます。
2. <b>接続</b>をタップし、音声が不安定な場合は<b>その他</b> → <b>ゲームと通話</b>を確認します。

Signal はメッセージと通話をエンドツーエンドで暗号化するため、プロキシや VPN サーバーが会話の内容を読むことはできません。ただし、プロキシにはあなたの IP アドレスが見えます。Signal の通話には TCP 443 が必要で、UDP（グループ通話用のポート 3478 と 10000 を含む）が許可されている環境で最も安定して動作します（[Signal サポート](https://support.signal.org/hc/articles/360056058012-Proxy-Support)）。

## うまくいかないとき

- メッセージは送れるのに通話が失敗する。サーバーが UDP をブロックしている可能性があります。パソコンでは<b>別のサーバー</b>を押し、Android では<b>ゲームと通話</b>を使ってください。
- Signal Desktop がオフラインのままになる。<b>パソコン全体</b>がオンになっているか確認してください。
- TLS プロキシのリンクでつながらない。運営者に確認するか、代わりに VPN に切り替えてください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
