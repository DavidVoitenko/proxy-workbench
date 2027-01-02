---
layout: guide
lang: ja
title: "Zoom とビデオ会議"
description: "Zoom の通話が固まったり参加できなかったりするときの対処法と、ビデオ会議に向いたサーバーの選び方。"
entrance: open
order: 32
---

# Zoom とビデオ会議

[English](zoom.md)

お使いのネットワークで Zoom 会議が固まる、音声が途切れる、または接続できない場合の手順です。

## 対処方法

1. [Zoom のネットワークガイド](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)では、遅延が増えるため、リアルタイムの音声と映像ではウェブプロキシを通さないことが推奨されています。Zoom に自分の IP アドレスが伝わっても問題ない場合は、[1 つのプログラムだけを VPN に通す](one-program.ja.md)を使って Zoom を VPN の対象外にできます。
2. お使いのネットワークで Zoom がブロックされている場合は、Proxy Workbench を開き、<b>ネット</b>を選んで<b>接続</b>を押し、<b>パソコン全体</b>をオンにします（[VPN を通す範囲を選ぶ](whole-computer.ja.md)）。これで Zoom の UDP メディア通信（[Zoom サポート](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)によるとポート 3478、3479、および 8801〜8810）が VPN を通ります。
3. <b>国</b>で近くの国を選びます（[国を選ぶ](choose-country.ja.md)）。
4. 会議の前に<b>速度とアドレスの安全性</b>を押して、速度と安定性を確認します（[速度とアドレスを確認する](check-connection.ja.md)）。
5. 短いテスト通話に参加して、マイクとカメラを確認します。

## Android スマホで

1. [Workbench VPN](phone-android.ja.md)を開き、<b>用途：すべて</b>をタップして<b>通話</b>を選びます。
2. <b>接続</b>をタップし、音声が遅れる場合は<b>その他</b> → <b>ゲームと通話</b>で UDP の遅延を確認します。

無料の公開サーバーは通話の途中で遅くなったり切れたりすることがあります。仕事の通話や長い会議には[自分のサーバー](own-server.ja.md)のほうが安定します。

## うまくいかないとき

- 音声や映像が途切れる。近い国を選ぶか<b>別のサーバー</b>を押し、通話中は HD ビデオをオフにしてください。
- Zoom にネットワークエラーが出る。<b>パソコン全体</b>がオンになっているか確認してください。職場や学校のネットワークでは、ファイアウォールの制限が厳しく、UDP が完全に遮断されていることがあります。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
