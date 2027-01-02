---
layout: guide
lang: ja
title: "自分のテレビに合う方法"
description: "テレビのメーカーと中に入っているシステムを調べ、そのシステムに合う接続方法を選びます。"
entrance: open
order: 16.5
---

# 自分のテレビに合う方法

[English](tv-brands.md)

大切なのはメーカー名ではなく、テレビの中に入っているシステムです。同じメーカーでも、モデルによって違うシステムが入っていることがあります。

## 1. システムを調べる

テレビの設定を開き、端末情報のページを探します。たいてい「システム」「サポート」「My Fire TV」などにあります。システム名は箱や起動画面、その機種の製品ページにも書かれていることが多いです。

## 2. メーカーを探す

| メーカー | 入っている可能性があるシステム |
| --- | --- |
| Samsung | [Tizen](https://www.samsung.com/uk/support/tv-audio-video/what-is-screen-mirroring-and-how-do-i-use-it-with-my-samsung-tv-and-samsung-mobile-device/) |
| LG | [webOS](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174) |
| Sony | [Google TV または Android TV](https://www.sony.com/electronics/support/articles/00200248) |
| Philips | [Google TV](https://usa.philips.com/c-e/so/televisions/android-tv.html) または [Titan OS](https://www.philips.co.uk/c-e/tv-buying-guide/tv-101/what-is-titan-os) |
| TCL | [Google TV](https://www.tcl.com/global/en/google-tv)、[Fire TV](https://www.tcl.com/eu/en/news/tcl-introduces-fire-tv-built-in)、または [Roku TV](https://support.roku.com/en-ca/article/how-to-know-if-you-have-a-roku-tv) |
| Hisense | [Google TV、Fire TV、Roku TV](https://www.hisense-usa.com/televisions)、または [VIDAA](https://www.vidaa.com/customer_support/what-is-vidaa/) |
| Xiaomi | [Google TV](https://www.mi.com/global/product/xiaomi-tv-a-pro-43-2026/specs/) または [Fire TV](https://www.mi.com/global/product/xiaomi-tv-f2-43-fire-tv/) |
| Haier | [Google TV または Android TV](https://www.haier.com/in/blogs/why-should-you-buy-haier-android-smart-tv.shtml) |
| Amazon Fire TV（スティックまたはテレビ） | [Fire OS または Vega OS](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) |
| Roku | [Roku OS](https://support.roku.com/en-us/article/connect-to-wifi) |
| Apple TV | tvOS |

この表は一例で、国や発売年によって異なります。ご自身のテレビに表示される内容を優先してください。

## 3. システムに合う方法を選ぶ

- <b>Google TV または Android TV：</b>バージョン 10 以降なら、[テレビにアプリを入れます](android-tv.ja.md)。
- <b>Fire OS 7 以降：</b>[Fire TV にアプリを入れます](fire-tv.ja.md)。Fire OS 6 と Vega OS では動きません。対処法は[こちらのページ](fire-tv.ja.md#自分の-fire-tv-に対応しているか)を見てください。
- <b>Tizen または webOS：</b>このアプリはインストールできません。[Samsung と LG](tv-samsung-lg.ja.md)を見てください。
- <b>Titan OS または VIDAA：</b>このアプリは Android 向けなのでインストールできません。パソコンから HDMI ケーブルでつなぐか、[自分のサーバーを設定したルーター](tv-console-router.ja.md#上級者向けルーター)を使います。テレビでゲートウェイと DNS を手動入力できる場合は、[ホームゲートウェイ](home-gateway.ja.md)も使えます。
- <b>Roku：</b>このアプリはインストールできず、[ネットワーク設定](https://support.roku.com/en-us/article/connect-to-wifi)で聞かれるのは接続方法、Wi-Fi ネットワーク、パスワードだけなので、ゲートウェイやプロキシの入力欄がありません。[自分のサーバーを設定したルーター](tv-console-router.ja.md#上級者向けルーター)か、[Windows のホットスポット](tv-samsung-lg.ja.md#through-a-windows-computer)を使います。
- <b>tvOS（Apple TV）：</b>[Apple TV で VPN を使う](apple-tv.ja.md)を見てください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
