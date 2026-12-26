---
layout: guide
lang: ja
title: "Workbench VPN が Android で求める権限とは？"
description: "Android が VPN アクセス、カメラ、通知、アップデートについて確認する理由を説明します。"
entrance: open
order: 2.1
---

# Workbench VPN が Android で求める権限とは？

[English](android-permissions.md)

アプリが通信を監視できるとスマホに表示され、許可してよいか判断に迷うことがあります。

1. [Workbench VPN](phone-android.ja.md) で<b>接続</b>をタップした直後に出た確認か確かめます。自分で接続を始めていない場合はキャンセルしてください。
2. どの相手を信頼して通信を通すか決めます。VPN アクセスを許可すると、アプリが通信の行き先を切り替えられます。サーバーを動かす相手には、どのサイトを開いたかが分かります。[安全に使えますか？](is-it-safe.ja.md)
3. ほかの確認画面は下の一覧と見比べてください。スマホの設定で権限を見直す手順は [Android のヘルプ](https://support.google.com/android/answer/9431959)にあります。

## 各権限の用途

| 権限 | 用途 |
| --- | --- |
| インターネットとネットワーク状態 | サーバーに接続し、ネットワークの切り替えを検知します。 |
| フォアグラウンドサービスと VPN 専用の種別 | アプリを閉じても接続を維持します。 |
| 通知 | 接続状態と VPN の操作ボタンを表示します。 |
| 再起動後の起動 | 前回の VPN 状態を確認し、再接続するかオフになったことを知らせます。 |
| カメラ | 操作したときに QR コードを読み取ります。代わりにリンクを貼り付けることもできます。 |
| 生体認証 | アプリロックを設定した場合に、本人確認をシステムに求めます。 |
| パッケージのインストールと確認なしでの更新 | Workbench VPN 自体の検証済みアップデートを Android に渡します。許可すると自動で更新できます。 |

アプリを選べるようにするため、VPN はインストール済みアプリの一覧を Android に問い合わせます。アプリ名はスマホ内にとどまります。[AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) の権限一覧に、マイク、連絡先、メッセージ、位置情報、すべてのファイルへのアクセスは含まれていません。自分で選んだファイルを開いたときだけ、そのファイルにアクセスできます。アプリが何を保存し、どこへ通信するかは[プライバシー](../privacy.md)で確認してください。

## 見覚えのない確認画面が出たら

キャンセルして、[アプリを入手した場所を確認](phone-android.ja.md)してください。チャットで誰かに頼まれても余計な権限は許可しないでください。相談するときは、コードや個人情報を含めず確認画面の文面だけを共有してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
