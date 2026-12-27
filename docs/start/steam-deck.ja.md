---
layout: guide
lang: ja
title: "Steam Deck：初回アップデートとゲームモードでの VPN"
description: "VPN ネットワーク経由で新しい Steam Deck をアップデートし、SteamOS を変更せずにゲームモードで WireGuard VPN を有効のままにする方法。"
entrance: open
order: 19.5
---

# Steam Deck：初回アップデートとゲームモードでの VPN

[English](steam-deck.md)

制限のあるネットワークで新しい Steam Deck が初回アップデートをダウンロードできない、またはゲームモードに戻ると VPN が切れる場合の手順です。

## 初回起動とアップデート

初期設定画面にはプロキシ欄がなく、通常の Android テザリングは VPN を通りません。すでに VPN が通っているネットワークに Steam Deck を接続してください。

- [自分のサーバーを入れたルーター](home-router.ja.md)、または [Linux のホームゲートウェイ](home-gateway.ja.md)。
- <b>パソコン全体</b>を有効にした Proxy Workbench を動かし、ホットスポット用にインターネット共有を設定した Windows パソコン（[Xbox](xbox.ja.md) を参照してください）。

[Valve のガイド](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28)によると、LCD モデルはバッテリー保管モードで出荷されます。電源を入れる前に、一度電源アダプターを短く接続してください。

## ゲームモードでの VPN

デスクトップモードで WireGuard プロファイルを追加すると、読み取り専用の SteamOS システムファイルを変更せずに NetworkManager 内に保存されます（[Steam Deck デスクトップ FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)）。

1. STEAM → Power → Switch to Desktop を押します（右トラックパッドでマウスを動かせ、STEAM + X でキーボードが開きます）。
2. [自分のサーバー](i-have-a-key.ja.md)用の WireGuard `.conf` ファイルを保存し、Steam Deck にコピーします。
3. System Settings → Connections（または Network）→ + → Import VPN connection を開き、`.conf` ファイルを選んで保存します。
4. 新しい VPN 接続の Connect をクリックし、ブラウザーでサイトが開くか確認します。
5. デスクトップの Return to Gaming Mode をダブルクリックします。モード切替後も VPN が有効か確認してください。スリープや再起動をまたいで維持されるとは限りません。オフにするときはデスクトップモードに戻って切断します。

自分のサーバーがない場合は、デスクトップモードのネットワーク設定で手動の HTTP/HTTPS プロキシを設定できます。[Android で VPN を共有](share-from-phone.ja.md)またはパソコンに表示される<b>アドレス</b>と<b>ポート</b>を使ってください。プロキシを使うアプリの TCP 通信だけがそこを通ります。UDP を使うオンラインゲームでは自分のアドレスが見えることがあります。

## うまくいかないとき

- スリープやアップデート後に VPN が消えた。デスクトップモードに切り替えて、保存済みの WireGuard プロファイルに再接続してください。`pacman` で VPN ツールをインストールしないでください。SteamOS のアップデートでシステム側の変更が消去されます。
- 共有を止めたあとインターネットにつながらない。デスクトップモードのネットワーク設定で手動プロキシをオフにしてください。
- 初回アップデートが止まる。VPN 付きルーターにつないだ有線 Ethernet アダプターか、より近いサーバーを試してください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
