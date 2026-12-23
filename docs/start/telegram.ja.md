---
layout: guide
lang: ja
title: "パソコンの Telegram をまた使えるようにする"
description: "アプリの起動中、キーもサーバーもなしで Telegram のメッセージを使えるようにします。"
entrance: open
order: 4
---

# パソコンの Telegram をまた使えるようにする

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3 より新しいバージョンが必要です。** バージョン番号は、アプリの画面のいちばん下にあります。[リリース一覧](https://github.com/DavidVoitenko/proxy-workbench/releases)にそれより新しいものがなければ、ここで説明するボタンはまだアプリにありません。
<!-- {% endcomment %} -->

キーもサーバーも要りません。アプリは Telegram の通信を、Telegram の公式サイトが使っているアドレスを通して送ります。そのため、見知らぬ人のサーバーが間に入ることはありません。メッセージは、いつもどおり Telegram 自身が暗号化します。これはメッセージのための方法です。通話には[キー](i-have-a-key.ja.md)が必要です。

**使うボタン：Telegram 用にオンにする**

## 手順

1. Proxy Workbench を開き、左側の**自由なインターネット**を選びます。初めてのときは**ブロックされたサイトを開く**を押します。アプリがまだない場合は、[ダウンロード](https://davidvoitenko.github.io/proxy-workbench/download.ja.html)し、[安全な開き方](../download-warnings.md#if-your-system-warns-about-a-download)（英語）を見て開いてください。
2. **自分のキーを使わない方法**、**Telegram** の順に押します。
3. **Telegram 用にオンにする**を押します。ボタンが **Telegram で開く**に変わります。
4. **Telegram で開く**を押します。Telegram を開いてよいかブラウザーに聞かれたら、許可します。
5. Telegram に、プロキシサーバー（アドレスは `127.0.0.1`）についての小さな画面が出ます。これはあなた自身のパソコンのことです。**プロキシに接続**（Connect Proxy）を押します。数秒でチャットが更新され始めます。

<!-- screenshot: ../assets/screenshots/open/telegram-on.ja.png | alt: Telegram 用にオンになり、「Telegram で開く」ボタンが出ている -->

Proxy Workbench が、Telegram アカウントの認証コードやパスワードを聞くことは決してありません。

Telegram を使っている間は、アプリを起動したままにしてください。ブラウザーのページは閉じてもかまいません。時計の近くにあるアイコンのメニューで**終了**（Quit）を選ぶまで、アプリは動き続けます。この方法で使えるのは、このパソコンの Telegram だけです。スマホについては、[Android](phone-android.ja.md) または [iPhone](phone-iphone.ja.md) の説明を見てください。

## 必要なくなったら

Telegram で**設定 → 詳細設定 → 接続の種類**（Settings → Advanced → Connection type）を開き、**プロキシを無効にする**（Disable proxy）を選びます。これを忘れたまま Proxy Workbench を削除すると、Telegram は Proxy Workbench を探し続け、つながりません。

## うまくいかないとき

- **Telegram がずっと接続中のまま。** アプリで**オフにする**を押し、もう一度 **Telegram 用にオンにする**、**Telegram で開く**の順に押します。
- **アプリを閉じたら Telegram が使えなくなった。** アプリをもう一度起動するか、上の説明のとおりにプロキシを無効にしてください。
- **何をしても使えない。** お使いのネットワークが、Telegram の公式サイトもブロックしているのかもしれません。その場合は、[キー](i-have-a-key.ja.md)か、[キーを使わない別の方法](no-key.ja.md)が必要です。

うまくいきませんでしたか。AI に尋ねるか、[プロジェクトのサポート](https://github.com/DavidVoitenko/proxy-workbench/discussions)に書いてください。
