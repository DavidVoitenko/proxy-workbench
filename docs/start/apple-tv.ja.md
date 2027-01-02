---
layout: guide
lang: ja
title: "Apple TV で VPN を使う"
description: "tvOS 17 以降の Apple TV に App Store の無料アプリを入れて自分のサーバーを使う方法、またはアプリなしで Linux のホームゲートウェイを使う方法です。"
entrance: open
order: 20.8
---

# Apple TV で VPN を使う

[English](apple-tv.md)

私たちのアプリは Apple TV では動きません。主な選択肢は 2 つあります。Apple TV（tvOS 17 以降）に App Store の無料 VPN アプリを入れて自分のサーバーや公開一覧を追加する方法と、Apple TV には何も入れず、有線接続の Linux パソコンで[ホームゲートウェイ](home-gateway.ja.md)を動かす方法です。

## 1. Apple TV の無料 App Store アプリ（tvOS 17 以降）

### iPhone や iPad と同じ sing-box プロファイルを使う

1. 両方の端末に App Store から [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) をインストールします。tvOS 17 以降、iOS または iPadOS 15 以降で、同じバージョンのアプリを使ってください。利用できるかは App Store によって異なります。
2. スマホまたはタブレットで[自動切り替えプロファイルを追加](iphone-auto-switch.ja.md)します。パソコンの**スマートフォンなどの端末 → iPhoneとApple TV**にあるコードを読み取ることもできます。プロファイルを保存し、自動更新（Auto Update）を確認してください。
3. 両方の端末を同じ自宅ネットワークにつなぎます。転送の際、sing-box は両方の端末で VPN をオフにするよう求めます。その間は通信が直接行われる可能性があるため、常に保護が必要な場合は後回しにしてください。ロックを解除したスマホまたはタブレットで sing-box を開いたままにしておきます。
4. Apple TV の sing-box で **New Profile → Import from iPhone or iPad → Select Device** を選びます。自分の端末を選んで確認し、テレビでプロファイルを選択します。端末が表示されない場合は、sing-box のローカルネットワークアクセスを確認し、ゲスト用ネットワークにつながっていないか確かめてください。
5. Apple TV で読み込んだプロファイルを選び、VPN を開始して tvOS の確認画面を許可し、使いたいアプリを開きます。スマホまたはタブレットで VPN を止めていた場合は、オンに戻してください。以降はスマホやパソコンなしでテレビ単独で接続できます。切断するときは、テレビの sing-box で VPN をオフにします。

[sing-box 公式ページ](https://sing-box.sagernet.org/en/docs/clients/apple/) · [tvOS での読み込み](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [端末選択画面](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### その他の無料アプリ

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) 以降、Apple TV HD と Apple TV 4K は標準の VPN アプリに対応しています。次の無料アプリも試せます。利用できるかは App Store によって異なります。

- <b>Karing</b>（[App Store](https://apps.apple.com/app/id6472431552)、開発元：Supernova Nebula LLC、tvOS 17.0 以降）。
- <b>Happ - Proxy Utility for TV</b>（[App Store](https://apps.apple.com/app/id6748297274)、開発元：Flyfrog LLC、tvOS 17.6 以降）。

手順：

1. Apple TV で App Store を開き、<b>Karing</b> または <b>Happ - Proxy Utility for TV</b> をインストールします。類似アプリを入れないよう、開発元名を確認してください。
2. [自分のサーバー](i-have-a-key.ja.md)のリンクを用意するか、[サーバーページ](https://proxyworkbench.com/servers.ja.html)から国別一覧のリンクをコピーします。
3. アプリの読み込み画面（スマホから、または Web アドレスから）に従って Apple TV にリンクを追加します。
4. 接続を開始し、tvOS の VPN 確認画面を許可します。

公開一覧の無料サーバーは見知らぬ人のもので、開いたサイトが見えます。大切なアカウントや銀行にはログインしないでください（[安全に使えますか？](is-it-safe.ja.md)）。

## 2. Linux のホームゲートウェイ（Apple TV にアプリ不要）

古いモデルを含むどの Apple TV でも使え、ルーターの設定も変えません。Ethernet ケーブルでルーターにつなぎ、Docker を動かしている常時起動の Linux パソコンが必要です。先に[自分に合っているか](home-gateway.ja.md#will-it-fit-me)を確認してください。

1. [家全体で VPN](home-gateway.ja.md#セットアップ) の手順でコンテナーを起動し、`steps` コマンドを実行します。
2. Apple TV で<b>設定 → ネットワーク</b>を開き、<b>Wi-Fi</b> または <b>Ethernet</b> を選びます。
3. <b>IPを構成</b>を開いて<b>手動</b>を選び、`steps` が表示した端末 IP アドレス、サブネットマスク、ルーター（コンテナーのアドレス）を入力します。
4. <b>DNSを構成</b>を開いて<b>手動</b>を選び、コンテナーのアドレスを入力します。
5. IPv4 専用のゲートウェイを通信が通り抜けないよう、ルーターの設定で IPv6 をオフにします（[IPv6 の確認](home-gateway.ja.md#check-ipv6)）。

Apple TV を通常のインターネットに戻すには、<b>IPを構成</b>と<b>DNSを構成</b>を<b>自動</b>に戻します。

## その他の方法

- <b>AirPlay 画面全体のミラーリング：</b>Mac、iPhone、iPad で VPN をオンにし、画面全体を Apple TV にミラーリングします（[Apple AirPlay](https://support.apple.com/en-us/102661)）。動画プレーヤー内の AirPlay ボタンを使うと、Apple TV が直接動画を取りに行くため VPN を通りません。
- <b>HDMI ケーブルまたはルーター：</b>パソコンを HDMI でつなぐか、[自分のサーバーを設定したルーター](tv-console-router.ja.md#上級者向けルーター)を用意します。

一般向けの Apple TV には Wi-Fi 設定に手動プロキシの項目がありません。tvOS での手動プロキシには MDM 構成プロファイルが必要です。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
