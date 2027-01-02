---
layout: guide
lang: ja
title: "Minecraft サーバーが VPN やプロキシを拒否する"
description: "パソコンや Android で、ほかのアプリは VPN を通したまま Minecraft だけ直接接続します。"
entrance: open
order: 23
---

# Minecraft サーバーが VPN やプロキシを拒否する

[English](minecraft.md)

VPN やプロキシがオンになっていると、Minecraft のマルチプレイヤーサーバーが接続を拒否することがあります。

多くのマルチプレイヤーサーバーは、ボットや BAN 回避を防ぐために、既知の VPN やプロキシのアドレスをブロックしています。[Minecraft ヘルプ](https://help.minecraft.net/hc/en-us)でも、マルチプレイにつながらないときは VPN、プロキシ、ファイアウォール、NAT、ポートを確認するよう案内しています。ゲームサーバーに自分の IP アドレスが見えてもかまわない場合だけ、例外を作ってください。同じ Java 実行ファイルを使うほかのプログラムも VPN の外を通ることがあります。

## パソコンで

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>すべての方法と設定</b>、<b>接続を通すサイトを選ぶ</b>の順に押します。
3. Windows または Linux では、<b>VPNを経由しないアプリ</b>の下の<b>アプリを選択</b>を押し、Minecraft Launcher と、それが起動するゲームまたは Java のファイルの両方を追加します（[1 つのアプリだけ VPN を通す](one-program.ja.md)を参照）。
4. Mac でアプリ選択がない場合は、<b>次を除くすべて</b>を選び、サーバーのドメイン名を入力します。サブドメインにも適用されます。
5. <b>保存</b>を押し、Minecraft を再起動してサーバーに入り直します。

## Android スマホで

1. [Workbench VPN](phone-android.ja.md) を開き、<b>その他</b>、<b>VPN を使うアプリ</b>の順にタップします。
2. <b>選んだアプリ以外すべて</b>を選び、Minecraft をオフにします。ゲームサーバーに自分のアドレスが見えるようになります。Android の設定で VPN なしの接続をブロックしている場合、ゲームはインターネットにつながらなくなります。
3. 前の画面に戻り、案内が出たら<b>今すぐ再接続</b>をタップして、Minecraft を再起動します。

パソコンでは、<b>常に自分のアドレスを隠す</b>がオンの間は例外リストが一時停止します。VPN やプロキシについては必ず各サーバーのルールに従ってください。

## うまくいかないとき

- サーバーがまだ拒否する。ランチャーが使っている Java 実行ファイルを追加したか確認してください。
- ネットワーク上で Minecraft 自体がブロックされている。ゲームを除外せず、VPN をオンのまま<b>パソコン全体</b>を有効にし、<b>別のサーバー</b>または[自分のプロキシ](own-proxy.ja.md)を試してください。
- ほかのマルチプレイエラー。ゲームのバージョンがサーバーと合っているか確認し、[Minecraft ヘルプ](https://help.minecraft.net/hc/en-us)でアカウントやファイアウォールに関する案内を確認してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
