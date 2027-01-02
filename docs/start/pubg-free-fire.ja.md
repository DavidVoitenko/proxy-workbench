---
layout: guide
lang: ja
title: "スマホで PUBG Mobile と Free Fire を使う"
description: "PUBG Mobile と Free Fire 向けに UDP 対応で遅延の低いサーバーを選び、ゲームの規約を確認します。"
entrance: open
order: 22
---

# スマホで PUBG Mobile と Free Fire を使う

[English](pubg-free-fire.md)

スマホで PUBG Mobile や Free Fire がマッチサーバーに接続できなかったり、途中で切断されたりする場合の手順です。

## Android スマホで

1. [Workbench VPN](phone-android.ja.md) を開き、<b>用途：すべて</b>をタップして<b>ゲーム</b>を選び、UDP に対応して遅延の低いサーバーを探します。
2. <b>接続</b>をタップします。アプリがサーバーを見つけたことを確認してください。
3. <b>その他</b>、<b>ゲームと通話</b>の順に開き、サーバーの UDP 応答時間を確認します。
4. <b>ゲーム向けサーバーを探す</b>をタップしてサーバーを比較し、速いサーバーが見つかれば切り替えます。
5. 選ばなかったアプリが直接接続になり、本来のアドレスがサイトに見えても問題ない場合は、<b>ゲームだけVPNを使う</b>で PUBG Mobile または Free Fire を選びます。ほかの選択も確認し、<b>今すぐ再接続</b>が表示されたらタップします。
6. ゲームを起動してマッチへの接続を確認します。iPhone の場合は、[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md)を見てください。

## 規約と ping について知っておくこと

VPN で ping が下がることはほとんどなく、ゲームやそのサーバーがブロックされているときに役立ちます。[PUBG Mobile 利用規約](https://www.pubgmobile.com/terms.html)と [Garena 利用規約](https://content.garena.com/legal/tos/tos_en.html)はどちらも、不正なネットワーク干渉や制限回避を禁止しています。共用の VPN アドレスで頻繁に IP や地域を切り替えると、自動セキュリティチェックや一時的なマッチ制限がかかることがあるため、マッチ中のサーバー変更は避け、自己責任で利用してください。無料サーバーはよく変わります。長時間プレイするなら[自分のサーバー](own-server.ja.md)のほうが安定します。無料サーバーではパスワードや決済情報を入力しないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- このサーバーでは通話やゲームが使えないことがある。そのサーバーは UDP をうまく通しません。Android で<b>ゲーム向けサーバーを探す</b>をタップするか、<b>国</b>で近くの国を選んでください。
- 検索できない。ゲーム向けサーバーの検索にはサーバー 1 台の接続が必要です。必要なら二重保護はオンのままにしてください。
- 遅延が高い。バックグラウンドのダウンロードを止め、モバイル通信や Wi-Fi の電波が安定しているか確認します。ゲームがブロックされていないなら、VPN を切ったほうが通常は ping が低くなります。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
