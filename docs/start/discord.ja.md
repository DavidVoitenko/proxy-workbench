---
layout: guide
lang: ja
title: "Discord：通話と画面共有"
description: "UDP に対応した VPN で Discord の通話エラーを直し、Discord だけを VPN に通します。"
entrance: open
order: 33
---

# Discord：通話と画面共有

[English](discord.md)

Discord のチャットが開かない、通話が RTC Connecting や No Route のまま止まる、または画面共有が失敗するときです。

[Discord の音声接続エラー](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)によると、Discord の通話には UDP が必要で、UDP に対応した VPN でしか動きません。ブラウザーだけのプロキシでは Discord の通話通信は通りません。

## Discord だけを VPN に通す（Windows と Linux）

1. Proxy Workbench を開き、<b>ネット</b>を選びます。<b>すべての方法と設定</b>、<b>接続を通すサイトを選ぶ</b>の順に押します。
2. ほかのプログラムが本来のアドレスを使ってもよい場合だけ先へ進みます。<b>プログラム</b>の下で<b>これらのプログラムだけ VPN を使う</b>を選び、<b>アプリを選択</b>を押して Discord を選びます（更新でバージョン別フォルダーに入っている場合は、その中の Discord 実行ファイルを選びます）。
3. <b>パソコン全体、すべてのプログラム（VPN）</b>をオンにして、プログラムごとの振り分けと UDP 転送を有効にします。
4. <b>保存</b>を押してから、<b>接続</b>を押します（[VPNを通す範囲を選ぶ](whole-computer.ja.md)）。

Mac でプログラムを選ぶ欄がない場合は、通話には<b>パソコン全体</b>をオンにし、ウェブチャットだけなら<b>自分のリストのサイトだけ</b>を使います。

## Android スマホで

1. [Workbench VPN](phone-android.ja.md) を開き、<b>用途：すべて</b>をタップして<b>通話</b>を選びます（または<b>その他 → ゲームと通話</b>を開きます）。
2. <b>接続</b>をタップします。ほかのアプリが直接接続してサイトに本来のアドレスが見えてもよい場合は、<b>その他 → VPN を使うアプリ → 選んだアプリのみ</b>を開き、Discord だけを選んだ状態にします。
3. 戻り、確認が表示されたら<b>今すぐ再接続</b>をタップします。Android が VPN なしの接続をブロックしている場合、ほかのアプリはインターネットに接続できません。

無料サーバーには UDP をブロックするものがあります。長い通話や画面共有には、[自分のサーバー](own-server.ja.md)を検討してください。無料サーバーでは Discord のパスワードを入力しないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## うまくいかないとき

- 通話が RTC Connecting や No Route のまま止まる。<b>パソコン全体</b>がオンになっているか確かめてから、<b>別のサーバー</b>を押して UDP を通すサーバーを探します。
- 更新のあとで Discord が動かなくなった。更新でプログラムファイルの場所が変わることがあります。古い行を削除し、新しい Discord ファイルを選び直してください。
- ブラウザーでだけ通話できる。[Discord サポート](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)の案内に従って、ファイアウォールやウイルス対策ソフトで Discord のルールを確認してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
