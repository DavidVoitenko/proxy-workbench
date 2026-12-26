---
layout: guide
lang: ja
title: "スマホの VPN を別のスマホやパソコンと共有する"
description: "Android の VPN を 2 台目のスマホ、USB ケーブル、またはプロキシ経由で共有する方法と、iPhone で使える 3 つの方法です。"
entrance: open
order: 2.25
---

# スマホの VPN を別のスマホやパソコンと共有する

[English](share-from-phone.md)

スマホで動いている VPN を 2 台目のスマホやパソコンと共有したいとき、または iPhone から共有しようとしてうまくいかなかったときの手順です。

<b>VPN をほかの端末で使う</b>（Android）

## Android から 2 台目のスマホへ

1. 1 台目の Android スマホで、Workbench VPN をサーバー経由で接続します。サーバーなしのモードでは共有できません。
2. スマホのテザリングをオンにするか、両方のスマホを同じ Wi-Fi ネットワーク（ゲスト用 Wi-Fi 以外）につなぎます。
3. <b>その他 → VPN をほかの端末で使う</b>を開き、<b>共有をオン</b>をタップします。QR コード、<b>アドレス</b>、<b>ポート</b>（通常は `8899`）が表示されます。
4. 2 台目のスマホで QR コードを読み取ります。
   - Workbench VPN が入った Android：<b>このスマホ経由で接続</b>をタップします。サーバーが UDP に対応していれば、通話や UDP のゲームも含め、すべてのアプリが 1 台目のスマホを通ります。
   - iPhone：設定ページを開いて `/proxy.pac` のアドレスをコピーし、設定 → Wi-Fi → i → プロキシを構成 → 自動 を開いて URL に貼り付けます（または<b>アドレス</b>と<b>ポート</b>を手動入力します）。
   - アプリなしの Android：この Wi-Fi ネットワークの設定を開き、手動プロキシを選んで<b>アドレス</b>と<b>ポート</b>を入力します。
5. 2 台目のスマホがプロキシ経由でサイトを開いたら、1 台目の Android スマホで<b>許可</b>をタップします。

## Android からパソコンへ（USB ケーブルまたはプロキシ）

標準の [Android テザリングと USB テザリング](https://support.google.com/android/answer/9059108)は VPN アプリを通しません（[VpnService](https://developer.android.com/reference/android/net/VpnService)）。代わりに<b>VPN をほかの端末で使う</b>を使います。

1. Android スマホで Workbench VPN をサーバー経由で接続します。
2. USB ケーブルの場合（Windows、Linux、または USB Ethernet に対応した macOS）は、先にデータ転送ケーブルでつなぎ、Android のネットワーク設定で USB テザリングをオンにします。無線の場合はテザリングをオンにするか、同じ Wi-Fi を使います。
3. <b>その他 → VPN をほかの端末で使う</b>を開き、<b>共有をオン</b>をタップします。アプリがローカルの<b>アドレス</b>、<b>ポート</b>（通常は `8899`）、`/proxy.pac` リンクを表示します。
4. パソコンでその `/proxy.pac` URL か、手動の HTTP/HTTPS の<b>アドレス</b>と<b>ポート</b>（ログイン名とパスワードは空欄）を設定します。設定場所は Windows（設定 → ネットワークとインターネット → プロキシ）、macOS（システム設定 → ネットワーク → 詳細 → プロキシ）、Linux のネットワーク設定、または単体のプログラムです。
5. パソコンで任意のサイトを開き、Android スマホで<b>許可</b>をタップします。

プロキシを使うアプリの TCP 通信だけがスマホを通ります。UDP を使うゲームやプロキシを無視するアプリは、本来のアドレスを見せることがあります。終わったらプロキシ設定を元に戻してください。共有が止まった場合、VPN が戻るとスマホは自動で再開を試みます。テザリングのアドレスが変わると、再承認が必要になることがあります。

## iPhone の場合の 3 つの方法

iOS の[インターネット共有](https://support.apple.com/en-us/111785)はモバイル通信を直接共有し、サードパーティの VPN アプリをほかの端末へ渡しません。代わりに次の 3 つの方法のどれかを使います。

1. iPhone のインターネット共有は回線用だけにオンにし、[パソコンの Proxy Workbench](connect.ja.md) または [Android の Workbench VPN](phone-android.ja.md) を動かします。
2. 同じ Wi-Fi で[パソコンの Proxy Workbench](phone-iphone.ja.md) を動かし、iPhone やほかの端末へ VPN を共有します（または [Linux のホームゲートウェイ](home-gateway.ja.md)を使います）。
3. [ルーター](home-router.ja.md)に[自分のサーバー](i-have-a-key.ja.md)への接続を設定し、各端末で接続を確認します。

## うまくいかないとき

- Android スマホに許可の確認が出ない。<b>共有をオン</b>をタップする前に USB テザリングまたはテザリングをオンにし、端末同士を隔離するゲスト用 Wi-Fi は避けてください。
- 停止後にインターネットにつながらない。2 台目のスマホやパソコンでプロキシをオフに戻してください。
- プライバシーに関する注意。ほかの人が運営する無料サーバーでパスワードを入力したり、銀行を開いたりしないでください（[安全に使えますか？](is-it-safe.ja.md)）。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
