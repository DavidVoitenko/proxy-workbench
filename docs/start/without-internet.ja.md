---
layout: guide
lang: ja
title: "インターネットなしでアプリを渡す"
description: "Wi-Fi、コード、USB メモリーを使って、身近な人にアプリとサーバーを渡します。"
entrance: open
order: 15
---

# インターネットなしでアプリを渡す

[English](without-internet.md)

相手がダウンロードページを開けない場合は、アプリと使えるサーバーを直接渡してください。

> <b>アプリをもらう方へ。</b> 知っている人からだけ受け取ってください。知らない人からのアプリは、端末で何でもできる可能性があります。

<b>使うボタン：アプリを共有</b>

## 同じ部屋にいる場合：Wi-Fi で渡す

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://proxyworkbench.com/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>すべての方法と設定</b>、<b>アプリを共有</b>の順に押します。<b>GitHubが開きませんか？</b>を開き、<b>オフラインで渡す</b>を押します。
3. <b>アプリを付ける</b>で、相手の端末のシステムを選びます。
4. <b>Wi-Fi で共有</b>を押します。QRコードと番号が表示されます。
5. 相手は同じ Wi-Fi につなぎ、カメラをQRコードに向けてページを開きます。ブラウザーに証明書の警告が表示されることがありますが、ページは自分のパソコンにあるため想定内です。そのあと番号を入力します。
6. 開いたページからアプリをダウンロードし、起動します。

<img src="../assets/screenshots/open/handoff-page.webp" alt="もう一方の端末用のコードと番号" width="440">

Android スマホからなら、<b>その他</b>、<b>アプリを共有</b>、<b>GitHubが開きませんか？</b>、<b>Wi-Fi で共有</b>の順にタップすると簡単です。Wi-Fi にインターネット接続は不要です。スマホのテザリングでも使えます。

## USB メモリーで渡す

1. [ダウンロードページ](https://proxyworkbench.com/download.ja.html)から相手のパソコン用のアプリをダウンロードします。[チェックサムを確認](../program/download-warnings.md#step-2-compare-the-checksum)し、ファイルを USB メモリーにコピーします。
2. アプリで<b>ネット</b>を選び、<b>すべての方法と設定</b>、<b>アプリを共有</b>の順に開きます。<b>GitHubが開きませんか？</b>を開き、<b>オフラインで渡す</b>を押して、<b>渡すサーバー</b>からサーバーを選びます。
3. <b>ファイルを作る</b>を押します。名前が `.pwopen` で終わるファイルと、パスワードが表示されます。
4. ファイルを USB メモリーにコピーします。パスワードは紙に書き、USB メモリーとは別に保管します。
5. 相手のパソコンに 2 つのファイルをコピーし、[アプリを安全に開きます](../program/download-warnings.md#step-3-open-the-file)。
6. アプリで同じ場所（<b>アプリを共有 → GitHubが開きませんか？ → オフラインで渡す</b>）を開き、<b>ファイルを受け取りました</b>を押します。名前が `.pwopen` で終わるファイルを選び、パスワードを入力します。
7. <b>ファイルを確認</b>、<b>サーバーを追加してファイルを保存</b>の順に押し、最後に<b>接続</b>を押します。

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: ファイルが保存され、パスワードがアプリに表示されている -->

<b>知っておいてください。</b> あなたのサーバーを受け取った人は、あなたと同じように使えます。信頼できる人にだけ渡してください。

## うまくいかないとき

- <b>保存したファイルが見つからない。</b> パスの横にある<b>コピー</b>を押します。Mac では Finder で Cmd+Shift+G を押して貼り付けます。Windows ではフォルダーのアドレス欄に貼り付け、末尾のファイル名を消して Enter を押します。
- <b>アプリの一部が見つからないと表示される。</b> ウイルス対策ソフトが削除した可能性があります：[対処方法](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)。または、対象システム用のアプリを追加してある場合は、<b>ファイルから取り込む</b>を押して `.pwopen` ファイルを選びます。
- <b>パスワードが合わない。</b> 紙に書いたものと、区切りごとに見比べてください。I、L、O、U は使われません。
- <b>ページの証明書についてブラウザーに警告される。</b> ページは自分のパソコンにあるため、想定内です。番号を照合してください。
- <b>相手が iPhone を使っている。</b> [iPhone の接続方法](phone-iphone.ja.md)を見てください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
