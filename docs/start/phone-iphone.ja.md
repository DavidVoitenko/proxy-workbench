---
layout: guide
lang: ja
title: "iPhone を接続する"
description: "コードを 1 つ読み取るだけで、パソコンから iPhone にキーを移せます。"
entrance: open
order: 6
---

# iPhone を接続する

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3 より新しいバージョンが必要です。** バージョン番号は、アプリの画面のいちばん下にあります。[リリース一覧](https://github.com/DavidVoitenko/proxy-workbench/releases)にそれより新しいものがなければ、ここで説明するボタンはまだアプリにありません。
<!-- {% endcomment %} -->

**iPhone は、[キー](i-have-a-key.ja.md)がないと接続できません。** Proxy Workbench には、iPhone 用のアプリがありません。パソコンにコードを表示し、それを App Store のアプリで読み取ります。そのあとは、パソコンがなくてもスマホだけで使えます。

**使うボタン：QR コードを表示**

## 手順

1. iPhone に、[下の一覧](#どのアプリを入れるか)からアプリを 1 つ入れます。よく似たアプリがあるので、開発元の名前を確かめてください。
2. パソコンで Proxy Workbench を開きます。**自由なインターネット**、**スマホとほかの人**、**スマホを接続**の順に選びます。
3. **スマホのアプリ**で、iPhone の一覧から同じアプリを選びます。**キー**で、自分のキーを選びます。
4. **QR コードを表示**を押します。白黒の四角い模様が出ます。
5. スマホでそのアプリを開き、プラス記号をタップして、コードの読み取りを選びます。カメラを四角い模様に向けます。
6. そのアプリで接続をオンにします。VPN 構成を追加してよいか iPhone が聞いてくるので、許可します。
7. これまで開けなかったサイトを開きます。

<!-- screenshot: ../assets/screenshots/open/phone-qr.ja.png | alt: スマホに移すキーの QR コードがパソコンに表示されている -->

## どのアプリを入れるか

- **Hiddify Proxy & VPN**、開発元は Holistic Resilience。無料。コードを読み取れます。
- **Happ - Proxy Utility**、開発元は Flyfrog LLC。無料。コードを読み取れます。
- **Streisand**、開発元は ARCADIA ODYSSEY INC。無料。コードを読み取れます。
- **Shadowrocket**、開発元は Shadow Launch Technology Limited。$2.99。コードを読み取れます。ロシアの App Store にもあります。
- **Karing**、開発元は Supernova Nebula LLC。無料。キーは貼り付けて入れます。ロシアの App Store にもあります。

これは、2026 年 12 月 22 日にアメリカとロシアの App Store に表示されていた内容です。価格はアメリカのものです。

> このコードは、あなたのキーそのものです。他人に見せたり、写真を投稿したりしないでください。これらのアプリは別の人たちが作っていて、このプロジェクトは管理していません。

## うまくいかないとき

- **コードが出ない。** Karing の場合、パソコンにコードは表示されません。メールなどで自分あてにキーを送り、iPhone でコピーします。Karing で設定を開き、構成を追加してキーを貼り付け、前の画面に戻って接続します。
- **パソコンがない。** iPhone でキーをコピーし、上のアプリのどれかに同じように貼り付けます。
- **App Store にこのアプリがない。** 一覧から別のアプリを選んでください。
- **無料のはずのアプリが、すぐにお金を求めてくる。** おそらく別のアプリです。開発元を確かめてください。
- **「このアプリが対応していないキー」** 別のアプリか、別のキーを選んでください。
- **スマホはつながるのに、サイトが開かない。** 別のキーを試してください。銀行や行政サービスしか開けない場合は、「[許可されたサイトしか開けない](allowed-sites-only.ja.md)」を読んでください。

うまくいきませんでしたか。AI に尋ねるか、[プロジェクトのサポート](https://github.com/DavidVoitenko/proxy-workbench/discussions)に書いてください。
