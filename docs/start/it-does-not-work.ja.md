---
layout: guide
lang: ja
title: "うまくいかないときの対処"
description: "アプリに表示されたメッセージを探して、次に押すボタンを確認します。"
entrance: both
order: 1
---

# うまくいかないときの対処

[English](it-does-not-work.md)

パソコンでは、左側の<b>ネット</b>を選び、大きな表示を見てください。今の状態が書かれています。Androidスマホでは、まず[問題はありませんか](#問題はありませんか)を開いてください。左側に<b>ネット</b>がない場合は、[ダウンロードページ](https://proxyworkbench.com/download.ja.html)からバージョン4.0.0以降を入れてください。

<b>使うボタン：もう一度試す</b>

<!-- help-tree: written by packaging/help_tree.py -->
<a id="tree"></a>

## 3つの質問で、やることは1つ

**どの端末ですか？**

<a id="computer"></a>

<details markdown="1">
<summary>パソコン</summary>

**何が表示されていますか？**

<a id="off"></a>

<details markdown="1">
<summary>未接続</summary>

大きな丸いボタンを押します。<br>[ボタン1つでブロックされたサイトを開く](connect.ja.md)

</details>

<a id="search"></a>

<details markdown="1">
<summary>サーバーを検索中が3分以上続く</summary>

ボタンを押していったん止め、もう一度押します。<br>[ボタン1つでブロックされたサイトを開く](connect.ja.md)

</details>

<a id="not-yet"></a>

<details markdown="1">
<summary>まだつながりません</summary>

**どのネットワークですか？**

- **自宅またはモバイル回線**<br>スマートフォンのテザリングをオンにし、パソコンの Wi‑Fi 一覧で選んで、もう一度お試しください。<br>[ボタン1つでブロックされたサイトを開く](connect.ja.md)
- **ホテル、カフェ、空港**<br>このネットワークでは先にログインまたは支払いが必要です。「ログインページを開く」を押すと、その後は検索が自動で再開します。<br>[ホテル、カフェ、空港の Wi-Fi](hotel-wifi.ja.md)
- **職場または学校**<br>職場や学校のパソコンでは管理者に確認してください。自分の端末ではモバイル回線に切り替えてください。<br>[学校や大学のネットワークでサイトがブロックされているとき](school-or-university-block.ja.md)
- **ここでは一部のサイトしか開けない**<br>このネットワークでは現在、許可されたサイトしか開けません。自宅の Wi-Fi など別のネットワークか、この制限に対応したキーをお試しください。<br>[許可されたサイトしか開けない](allowed-sites-only.ja.md)

</details>

<a id="offline"></a>

<details markdown="1">
<summary>インターネット未接続</summary>

**どのネットワークですか？**

- **自宅またはモバイル回線**<br>インターネットにつながっていません。Wi-Fi またはケーブルを確認して、もう一度お試しください。<br>[接続済みなのに何も開かない](connected-but-nothing-opens.ja.md)
- **ホテル、カフェ、空港**<br>このネットワークでは先にログインまたは支払いが必要です。アドレスを隠すため、インターネットは遮断されています。「ログインページを開く」を押すとそのページだけが開き、その後はアプリが自動で続けます。<br>[ホテル、カフェ、空港の Wi-Fi](hotel-wifi.ja.md)
- **職場または学校**<br>職場や学校のパソコンでは管理者に確認してください。自分の端末ではモバイル回線に切り替えてください。<br>[学校や大学のネットワークでサイトがブロックされているとき](school-or-university-block.ja.md)

</details>

<a id="weak"></a>

<details markdown="1">
<summary>接続が弱い</summary>

操作は不要です。別のサーバーを選んでいます<br>[速度と接続先を確認する](check-connection.ja.md)

</details>

<a id="bare"></a>

<details markdown="1">
<summary>オン（サーバーなし）</summary>

サーバー経由で接続<br>[接続済みなのに何も開かない](connected-but-nothing-opens.ja.md)

</details>

<a id="site"></a>

<details markdown="1">
<summary>サイトが開かない場合</summary>

すでに接続されています。サイトのページを再読み込みしてください。<br>[サイトやメッセージアプリが開かない](site-does-not-open.ja.md)

</details>

<a id="nothing"></a>

<details markdown="1">
<summary>接続済みなのに何も開かない</summary>

別のサーバーを選んでください。それでも開かない場合は、「切断」を押してインターネット接続、日付と時刻、別のVPNがオンになっていないかを確認してください。<br>[接続済みなのに何も開かない](connected-but-nothing-opens.ja.md)

</details>

<a id="proxy"></a>

<details markdown="1">
<summary>自分のサーバーが応答しません。</summary>

このプロキシは応答しません。アドレスとポートを確認するか、販売元に問い合わせてください。<br>[自分のプロキシで接続する](own-proxy.ja.md)

</details>

<a id="after-vpn"></a>

<details markdown="1">
<summary>VPN 後のインターネットを直す</summary>

VPN をオフにしてから接続できなくなりましたか？何も変更せず、サイトも開かずにこのパソコンの設定を確認します。アプリ名は手がかりであり、原因は別のことがあります。<br>[VPN 後のインターネットを直す](fix-internet.ja.md)<br>[インターネットがまったく使えなくなったとき](#gone)

</details>

<a id="start"></a>

<details markdown="1">
<summary>システムがアプリを開かせてくれない。</summary>

[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)（英語）を見てください。

</details>

[アプリの全メッセージ](messages.ja.md#computer)

</details>

<a id="android"></a>

<details markdown="1">
<summary>Androidスマートフォン</summary>

**何が表示されていますか？**

[すべて正常か確認](#health)

<a id="android-blocked"></a>

<details markdown="1">
<summary>インターネットは使えますが、試した方法はすべてこのネットワークにブロックされました。別のネットワークを試すのが確実です。</summary>

**どのネットワークですか？**

- **自宅またはモバイル回線**<br>別のネットワークを選ぶ<br>[Androidスマホでブロックされたサイトを開く](phone-android.ja.md)
- **ホテル、カフェ、空港**<br>このネットワークでは、まず専用ページでログインする必要があります。ログインすると、自動で検索が始まります。<br>[ホテル、カフェ、空港の Wi-Fi](hotel-wifi.ja.md)
- **職場または学校**<br>職場や学校のパソコンでは管理者に確認してください。自分の端末ではモバイル回線に切り替えてください。<br>[学校や大学のネットワークでサイトがブロックされているとき](school-or-university-block.ja.md)
- **ここでは一部のサイトしか開けない**<br>このネットワークでは今、許可されたサイトしか開けません。モバイルデータ通信の場合は、機内モードを一度オンにしてからオフにすると改善することがあります。<br>[許可されたサイトしか開けない](allowed-sites-only.ja.md)

</details>

<a id="android-offline"></a>

<details markdown="1">
<summary>ネットワークはありますが、インターネットが応答しません。ルーターや残高を確認するか、別のネットワークをお試しください。</summary>

インターネットにつながっていません。Wi-Fi、モバイルデータ、残高を確認して、もう一度お試しください。<br>[接続済みなのに何も開かない](connected-but-nothing-opens.ja.md)

</details>

<a id="android-country"></a>

<details markdown="1">
<summary>この国のサーバーは今どれも応答しません。後でもう一度試すか、「ほかの方法」で「最速の国を使う」を選んでください。</summary>

最速の国を使う<br>[国を選ぶ](choose-country.ja.md)

</details>

<a id="android-vpn"></a>

<details markdown="1">
<summary>別のVPNがオンのため、このアプリを使えません。</summary>

VPN の設定を開く<br>[VPN をオフにする・削除する方法](turn-off-vpn.ja.md)

</details>

<a id="android-permission"></a>

<details markdown="1">
<summary>VPN を使うには Android での許可が必要です。表示される画面で許可してください。</summary>

VPN が許可されませんでした。もう一度ボタンをタップし、Android の画面で許可してください。<br>[Workbench VPN が Android で求める権限とは？](android-permissions.ja.md)

</details>

<a id="android-site"></a>

<details markdown="1">
<summary>サイトが開かない場合</summary>

すでに接続されています。サイトのページを再読み込みしてください。<br>[サイトやメッセージアプリが開かない](site-does-not-open.ja.md)

</details>

[アプリの全メッセージ](messages.ja.md#android)

</details>

<a id="iphone"></a>

<details markdown="1">
<summary>iPhoneとApple TV</summary>

**iPhone / iPad**. sing-boxで選択中のプロファイルとVPNのスイッチを確認してください。ショートカットが動かないときは、sing-boxでVPNをオンにしてください。 サーバー一覧を更新し、別の国を選んでもう一度確認してください。 [設定の切り替え方](iphone-auto-switch.ja.md) · [アプリもApp Storeも使わない方法](iphone-built-in-vpn.ja.md)

</details>

<a id="tv"></a>

<details markdown="1">
<summary>テレビとゲーム機</summary>

- [テレビ、ゲーム機、ルーターで使う](tv-console-router.ja.md)
- [Android TV、Google TV、テレビボックス、Apple TV、Samsung、LG](android-tv.ja.md)
- [Fire TV Stick：VPN アプリをインストールする](fire-tv.ja.md)
- [PlayStation：PS5とPS4でVPNを使う](playstation.ja.md)
- [XboxでVPNを使う：テザリング、ケーブル、ルーター](xbox.ja.md)
- [Nintendo SwitchとSwitch 2でVPNを使う](nintendo-switch.ja.md)

</details>
<!-- /help-tree -->

## 自分のプロキシが応答しない

1. <b>すべての方法と設定</b>を押し、<b>上級者向け</b>、<b>自分のサーバー</b>の順に選びます。
2. <b>すべて確認</b>を押します。使えるプロキシやサーバーには<b>84 ms</b>のような数字が表示されます。
3. すべて<b>使えません</b>と表示される場合は、販売元に別のプロキシを頼みます。または削除して<b>ネット</b>に戻り、<b>接続</b>を押すと、アプリが無料サーバーを探します。

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: 確認後のサーバー一覧。応答時間と「使えません」の表示があります -->

<a id="gone"></a>

## インターネットがまったく使えなくなったとき

この部分を今すぐ写真に撮ってください。インターネットが使えないと、このページを開けません。

1. Proxy Workbenchを起動し、<b>ネット</b>を選びます。パソコンのネットワーク設定が元に戻っていないと表示されたら、<b>詳細</b>、<b>設定を元に戻す</b>の順に押します。大きなボタンが<b>切断</b>なら押してください。
2. アプリが起動しない場合は、プロキシを手動でオフにします。
   - <b>Windows：</b> <b>設定 → ネットワークとインターネット → プロキシ</b>を開き、<b>手動プロキシの設定</b>を探します。Windows 11では、<b>プロキシサーバーを使う</b>の横のボタンを押し、スイッチをオフにして<b>保存</b>を押します。Windows 10では、<b>プロキシサーバーを使う</b>をオフにします。
   - <b>Mac：</b> <b>システム設定 → ネットワーク</b>を開き、接続を選んで<b>詳細 → プロキシ</b>に進みます。<b>Webプロキシ（HTTP）</b>と<b>セキュアWebプロキシ（HTTPS）</b>をオフにして、<b>OK</b>を押します。

<a id="health"></a>

## 問題はありませんか

Androidアプリで<b>その他</b>を開き、次に<b>ヘルプ</b>を開いて、最初の行にある<b>すべて正常か確認</b>をタップします。接続に失敗した後は、同じ行が<b>ほかの方法</b>にも表示されます。

1. <b>確認</b>をタップします。
2. 数秒待ちます。アプリがインターネット、スマホの設定、サーバーリスト、VPNを確認し、最初に直すべきことを示します。
3. 各行に状態が表示されます。アプリで対処できる場合はボタンも表示されます。一番下には、最初に何をすればよいかを短く示す文が表示されます。
4. プロジェクトに連絡する場合は、<b>レポートをコピー</b>をタップします。コピーされる文章にはアドレス、ネットワーク名、サイト名、アプリ名は含まれません。

アドレスを隠す設定や二重保護を使っている場合、同意しない限り、インターネットへの直接接続確認は行われません。

## 人に相談する

1. パソコンでは、エラーのカード、接続確認、または<b>使い方</b>にある<b>うまくいきませんか？ご連絡ください</b>を押します。Androidスマホでは、<b>まだ接続できていません</b>のカードまたは<b>その他</b>にある<b>うまくいきませんか？ご連絡ください</b>をタップします。
2. 開きたかったサイトと、何が起きたかを書きます。パスワード、キー、個人のアドレスは書かないでください。メモの下に表示される文章を確認します。
3. <b>コピーして Telegram を開く</b>（GitHubのアカウントは不要）または<b>コピーして GitHub を開く</b>を選び、チャットか新しいディスカッションに貼り付けます。今どちらもブロックされている場合は、<b>コピーのみ</b>を選んであとで送ってください。アプリが自動で送信することはありません。

## うまくいかないとき

- **システムがアプリを開かせてくれない。** [安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)（英語）を見てください。
- **接続済みなのに何も開かない。** [5つの原因を順に確認](connected-but-nothing-opens.ja.md)。
- **別のVPNが邪魔をしている。** [オフにするか削除する](turn-off-vpn.ja.md)。
- **VPNの料金を請求された？** [解約する方法](cancel-vpn-subscription.ja.md)。
- **プロキシが少なすぎる。** [使える無料プロキシを探す](find-free-proxies.ja.md)を見てください。
- **スマホのアプリが動かない。** [Android](phone-android.ja.md#うまくいかないとき)または[iPhone](phone-iphone.ja.md#うまくいかないとき)を見てください。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
