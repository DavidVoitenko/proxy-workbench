---
layout: guide
lang: ja
title: "Samsung と LG のテレビで VPN を使う"
description: "Tizen や webOS にはこの VPN アプリを入れられません。ホームゲートウェイ、またはテレビの近くのパソコンやスマホを使います。"
entrance: open
order: 20.3
---

# Samsung と LG のテレビで VPN を使う

[English](tv-samsung-lg.md)

Samsung のテレビは Tizen、LG のテレビは webOS で動いています。このアプリはインストールできません。ネットワーク設定で IP アドレス、サブネットマスク、ゲートウェイ、DNS は入力できます（[Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/)、[LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)）が、HTTP プロキシの設定画面がないため、このアプリのアドレスとポートは入力できません。

## ホームゲートウェイ経由でつなぐ

<b>必要なもの：</b>ルーターに有線ケーブルでつなぎ、電源を入れたままにしておく Linux パソコン。先に[ホームゲートウェイを設定](home-gateway.ja.md)すると、テレビに入力する 4 つの数字が表示されます。

1. Samsung：Settings → General（または Connection）→ Network → Network Status → IP Settings を開きます。IP setting と DNS setting を Enter manually にします。
2. webOS 6 以降の LG：All Settings → General → Network を開き、有線または Wi-Fi 接続を選んで Edit（Wi-Fi は Advanced Wi-Fi Settings）を開きます。Set Automatically をオフにします。古いモデルでは All Settings → Network または Connection から開きます。
3. ゲートウェイが表示した IP アドレス、サブネットマスク、ゲートウェイ、DNS を入力して接続します。
4. 元に戻すときは、すべてを自動に戻します。

ルーターの [IPv6 も確認](home-gateway.ja.md#check-ipv6)してください。確認しないと、一部の通信が VPN を通らずに外へ出てしまいます。

<a id="through-a-windows-computer"></a>

## Windows パソコン経由でつなぐ

テレビをパソコンが作る Wi-Fi に接続します。

1. Proxy Workbench で<b>ネット</b>を選び、<b>接続</b>を押します。<b>すべての方法と設定</b>を開き、<b>パソコン全体</b>をオンにします。Windows から確認が出たら<b>はい</b>を押します。
2. Windows で<b>設定 → ネットワークとインターネット → モバイル ホットスポット</b>を開き、オンにします。
3. テレビでその Wi-Fi ネットワークに接続します。

Windows のバージョンによっては、VPN を通らない通常の回線が共有されることがあります。テレビでいつもの国が表示されたままなら、ホームゲートウェイか[パソコンからの有線ケーブル](xbox.ja.md#windowsパソコンと有線lanで接続)を使ってください。

## パソコンやスマホの画面を映す

動画は VPN を通る端末側で再生し、テレビは映像を表示するだけになります。

- パソコンから HDMI ケーブルでつなぐのが一番簡単です。
- ケーブルなしの場合：Windows は [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display)、Mac は[画面ミラーリング](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac)、スマホは [Samsung ミラーリング](https://www.samsung.com/us/support/answer/ANS10001896/)または [LG ミラーリング](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809)を使います。機種によっては、これらの機能に対応していない場合があります。
- 画面全体をミラーリングしてください。動画の中のキャストボタンを押すと、テレビが直接動画を読み込み、VPN を通らなくなります。
- ミラーリングで VPN 設定のエラーが出た場合、Samsung は VPN をオフにするよう案内しています。その場合はケーブルを使ってください。有料サービスによってはミラーリング自体が許可されていません。

スマホのテザリングは使えません。スマホアプリはアドレスとポートで VPN を共有しますが、これらのテレビには入力欄がないためです。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
