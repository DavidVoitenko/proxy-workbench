---
layout: guide
lang: ja
title: "ほかの人がネットにつなぐのを手伝う"
description: "1 日の通信量や時間帯を決めて、Proxy Workbench から Tor 用の Snowflake ヘルパーを動かします。"
entrance: expert
order: 33.5
---

# ほかの人がネットにつなぐのを手伝う

[English](help-others-connect.md)

あなたのネットが自由につながるとき、自分の IP アドレスをサイトに見せずに、制限された環境にいる人が Tor につながるのを手伝える仕組みです。

1. Tor Project の `snowflake-proxy` をインストールします。[Snowflake のスタンドアロン設定ガイド](https://community.torproject.org/relay/setup/snowflake/)に従ってください。別のプログラムを入れたくない場合は、[Snowflake](https://snowflake.torproject.org/) のブラウザー拡張機能も使えます。以下の手順はスタンドアロン版向けです。
2. Proxy Workbench でヘルパーの画面を開きます。<b>ネット → すべての方法と設定 → 他の人と使う → 見知らぬ人を助ける</b>へ進みます。
3. プログラムのファイルを選びます。Proxy Workbench が `snowflake-proxy` を自動で見つけられなかった場合は、<b>選択…</b>を押してファイルを選びます。まだ持っていない場合は、その画面に<b>Snowflakeのサイトを開く</b>が表示されます。
4. 上限を決めます。<b>同時に助ける人数</b>（1〜100）、<b>1 日の通信量（MB）</b>（任意）、現地時間の<b>開始時刻</b>と<b>終了時刻</b>（任意）を入力します。自動で一時停止させたい場合は、バッテリーと従量課金の回線のチェックを外したままにします。
5. 注意を読んでオンにします。<b>変更内容を確認</b>を押し、注意点（手助けした相手と Tor Project にはあなたの IP アドレスが見えます。サイト側には Tor の出口サーバーが見えます。アップロードが遅くなることがあります）を読んでから、<b>読みました。協力します</b>にチェックを入れ、<b>協力を始める</b>を押します。
6. いつでも停止や変更ができます。<b>協力をやめる</b>を押すと一時停止し、設定を編集できます。代わりに友人を直接助けたりオフラインでアプリを渡したりするには、[身近な人とインターネットを共有する](help-relatives.ja.md)と[インターネットなしでアプリを渡す](without-internet.ja.md)を見てください。

## うまくいかないとき

`snowflake-proxy` の実行ファイルそのものを選んだか確認してください。時間帯は両方入力するか、24 時間協力するなら両方空欄にします。厳しい NAT やファイアウォールが中継を遮ることがあります。ほかの方法は[ほかの人にアクセスを渡す](../vpn/access-for-others.md)を見てください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
