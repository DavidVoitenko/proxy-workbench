---
layout: guide
lang: ja
title: "Signal のメッセージ、通話、TLS プロキシ"
description: "VPN 経由で Signal を接続する方法、プロキシリンクを開く方法、Linux で自分の Signal TLS プロキシを始める方法。"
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

## 自分の Signal プロキシを動かす

1. Linux の Docker、そのサーバーに向けたドメイン、そして `/etc/letsencrypt/live/` にそのドメイン用の証明書がすでにある必要があります。TCP 443 が空いているアドレスを使ってください。そのポートに接続できる人は誰でも、このプロキシを Signal に使えます。
2. 両方の例を、自分のサーバーの IPv4 アドレスとドメインに置き換えてください。サーバーのターミナルで次を実行します。

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. 実行予定を確認し、`yes` と入力して開始します。`--confirm` を付けないと、予定だけが表示されます。表示された QR コードを読み取るか、リンクをスマホで開き、Signal で確認してください。リンクは必要な人にだけ直接送ってください。
4. 終わったら、Signal でプロキシを無効にし、表示されたコマンドに `--stop` を付けて実行します。証明書の更新については[サーバーガイド](../gateway/whatsapp-proxy.md)（英語）、公式の手順については [Signal 公式プロジェクト](https://github.com/signalapp/Signal-TLS-Proxy)を見てください。

## Androidスマホで

1. [Workbench VPN](phone-android.ja.md)を開き、<b>用途：すべて</b>をタップして<b>通話</b>を選びます。
2. <b>接続</b>をタップし、音声が不安定な場合は<b>その他</b> → <b>ゲームと通話</b>を確認します。

Signal はメッセージと通話をエンドツーエンドで暗号化するため、プロキシや VPN サーバーが会話の内容を読むことはできません。ただし、プロキシにはあなたの IP アドレスが見えます。Signal の通話には TCP 443 が必要で、UDP（グループ通話用のポート 3478 と 10000 を含む）が許可されている環境で最も安定して動作します（[Signal サポート](https://support.signal.org/hc/articles/360056058012-Proxy-Support)）。

## うまくいかないとき

- メッセージは送れるのに通話が失敗する。サーバーが UDP をブロックしている可能性があります。パソコンでは<b>別のサーバー</b>を押し、Android では<b>ゲームと通話</b>を使ってください。
- Signal Desktop がオフラインのままになる。<b>パソコン全体</b>がオンになっているか確認してください。
- TLS プロキシのリンクでつながらない。運営者に確認するか、代わりに VPN に切り替えてください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
