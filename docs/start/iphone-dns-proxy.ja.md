---
layout: guide
lang: ja
title: "1 ファイルの暗号化 DNS と 1 行の Wi-Fi プロキシ"
description: "iPhone にアプリを入れずに Proxy Workbench がすでに使える 2 つの方法です。暗号化 DNS プロファイルと、1 行の自動 Wi-Fi プロキシを紹介します。"
entrance: open
order: 14.6
---

# 1 ファイルの暗号化 DNS と 1 行の Wi-Fi プロキシ

[English](iphone-dns-proxy.md)

どちらの方法も Proxy Workbench にすでにあり、同じ Wi-Fi 上のパソコン経由で動きます。暗号化 DNS プロファイルはターミナルから配信し、1 行の Wi-Fi プロキシはデスクトップアプリの中にあります。どちらも自宅 Wi-Fi の外では本格的な VPN の代わりにはなりません。

## 1 ファイルの暗号化 DNS（iOS 14 以降）

`.mobileconfig` プロファイルは、Cloudflare（`cloudflare`）、Google（`google`）、Quad9（`quad9`）、または AdGuard（`adguard`）経由で DNS の問い合わせを暗号化します。VPN ではなく、単純なブロックから DNS 問い合わせを隠すだけで、IP アドレスは変わりません（[プロキシ、VPN、Tor、DNS](vpn-proxy-tor-dns.ja.md)）。

1. パソコンのターミナルで次を実行します。

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   `cloudflare` は `google`、`quad9`、`adguard` に置き換えられます。
2. 同じ Wi-Fi の iPhone のカメラで QR コードを読み取り、ページを <b>Safari</b> で開きます（ほかのブラウザーではプロファイルをインストールできません）。パソコンの証明書についての警告は想定内です。アドレスが一致している場合だけ進んでください。
3. <b>設定をダウンロード</b>、<b>許可</b>の順にタップします。
4. 8 分以内に<b>設定 → プロファイルがダウンロード済み</b>を開き、<b>インストール</b>をタップします（[Apple](https://support.apple.com/102400)）。

あとでプロファイルを削除するには、<b>設定 → 一般 → VPNとデバイス管理</b>を開き、<b>プロファイルを削除</b>をタップします（[Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)）。デスクトップ版のボタンやサイト上の直接ダウンロード用 `.mobileconfig` はまだないため、今のところターミナルからのみ使えます。詳細：[Connect phones from the computer](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone)。

## Wi-Fi の 1 行プロキシ

iPhone にアプリを入れずに、Safari とほとんどの iPhone アプリの通信をパソコンの Proxy Workbench 接続に通します（[Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)）。

1. パソコンで<b>ネット</b>を開き、<b>接続</b>を押して<b>接続しました</b>と表示されるのを待ちます。
2. <b>すべての方法と設定 → スマートフォン、テレビ、ゲーム機、ルーターを接続 → iPhone → アプリなしで、この Wi-Fi 経由</b>の順に押します（ターミナル：`proxy-workbench unblock share --wifi`）。
3. iPhone で QR コードを読み取り、<b>アドレスをコピー</b>をタップします。
4. <b>設定 → Wi-Fi</b> を開き、自分のネットワークの横の「i」をタップして、一番下の<b>プロキシを構成</b>を開き、<b>自動</b>を選んで <b>URL</b> にアドレスを貼り付け、<b>保存</b>をタップします。
5. スマホのページに戻り、<b>確認</b>をタップします。

<b>制限：</b> 使えるのは、パソコンの電源が入っていて同じ Wi-Fi につながっている間だけです（近くにパソコンがないときに遠くから使える 1 行プロキシはありません）。通話、ゲーム、メール、一部のメッセージアプリはパソコンを経由しません。使い終わったら<b>プロキシを構成</b>を<b>オフ</b>に戻してください。戻さないと、パソコンの電源を切っている間、サイトが開かなくなります。詳細：[iPhoneを接続する3つの方法](phone-iphone.ja.md#2-アプリなしでこのwi-fiを使う)。

パソコンで無料サーバーを使っている場合、サーバーは見知らぬ人が運営しており、どのサイトを開いたかがわかります。その接続中はパスワードを入力したり、銀行のサイトやアプリを開いたりしないでください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
