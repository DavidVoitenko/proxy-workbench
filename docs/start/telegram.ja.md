---
layout: guide
lang: ja
title: "パソコンで Telegram を使えるようにする"
description: "アプリの起動中、サーバーやアカウントを用意せず Telegram のメッセージを使います。"
entrance: open
order: 6
---

# パソコンで Telegram を使えるようにする

[English](telegram.md)

サーバーは必要ありません。アプリは Telegram の公式サイトが使うアドレスを通して通信するため、間に知らない人のサーバーは入りません。メッセージはいつもどおり Telegram 自身が暗号化します。この方法はメッセージ用です。通話には[ボタン 1 つで接続](connect.ja.md)し、[パソコン全体](whole-computer.ja.md)を選んでください。

**使うボタン：Telegram 用にオンにする**

## 手順

1. Proxy Workbench を開き、左側の**ネット**を選びます。アプリがまだない場合は、[ダウンロード](https://davidvoitenko.github.io/proxy-workbench/download.ja.html)し、[安全に開く方法](../download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. **すべての方法と設定**、**無料で使う：サーバー不要、Telegram**、**Telegram**の順に押します。
3. **Telegram 用にオンにする**を押します。ボタンが**Telegram で開く**に変わります。
4. **Telegram で開く**を押します。ブラウザーから Telegram を開くか聞かれたら、許可します。
5. Telegram に、アドレス `127.0.0.1` のプロキシサーバーについて小さな画面が表示されます。これは自分のパソコンです。**プロキシに接続**（Connect Proxy）を押します。
6. 数秒するとチャットが更新されます。

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram が有効で「Telegram で開く」ボタンが表示されている" width="440">

**知っておいてください。** Proxy Workbench が Telegram アカウントの確認コードやパスワードを尋ねることはありません。

Telegram を使う間はアプリを起動したままにします。ブラウザーのページは閉じてもかまいません。Mac では時計の近くにあるメニューから、Windows ではスタートメニューの**Proxy Workbench を終了**からアプリを終了するまで動き続けます。アプリを起動するたびに、ここでもう一度オンにしてください。この設定はこのパソコンの Telegram だけに適用されます。スマホでは[Android](phone-android.ja.md)または[iPhone](phone-iphone.ja.md)を確認してください。

## 使わなくなったら

Telegram で**設定 → 詳細 → 接続の種類**を開き、**プロキシを無効にする**を選びます。この手順を忘れて Proxy Workbench を削除すると、Telegram は接続先を探し続けてつながりません。

## うまくいかないとき

- **Telegram が接続中のままになる。** アプリで**オフにする**を押してから、**Telegram 用にオンにする**、**Telegram で開く**の順にやり直します。
- **アプリを閉じた後、またはパソコンの再起動後に Telegram が止まる。** アプリを起動して同じ画面を開き、**Telegram 用にオンにする**をもう一度押します。Telegram は自動で再接続します。上記の手順でプロキシをオフにする方法もあります。
- **何をしてもつながらない。** ネットワークが Telegram の公式サイトもブロックしている可能性があります。その場合は[ボタン 1 つで接続](connect.ja.md)してください。
