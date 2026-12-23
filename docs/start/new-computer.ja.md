---
layout: guide
lang: ja
title: "新しいパソコンに移す"
description: "プロキシ、設定、結果はひとつのフォルダーにあります。コピーすれば、続きから使えます。"
entrance: open
order: 12
---

# 新しいパソコンに移す

[English](new-computer.md)

プロキシ、サーバー、設定、結果はひとつのフォルダーにあります。コピーすれば、続きから使えます。

## 手順

1. 古いパソコンでアプリを終了します。Mac では時計の横のメニューから、Windows ではスタートメニューの **Proxy Workbench を終了**から終了します。画面を閉じるだけでは終了しません。
2. 下の表にあるフォルダーを開き、ひとつ上の階層に移動します。`proxy-workbench` フォルダー全体を USB メモリーにコピーします。
3. 新しいパソコンで[アプリをダウンロード](https://davidvoitenko.github.io/proxy-workbench/download.ja.html)し、[使えるように準備](../program/download-warnings.md#if-your-system-warns-about-a-download)します。まだ起動しないでください。
4. 表にある場所へ `proxy-workbench` フォルダーを置きます。
5. アプリを起動します。プロキシと設定が引き継がれています。**接続**を押します。
6. USB メモリーのコピーを削除します。

| システム | フォルダーの場所 | 開き方 |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | どのフォルダーでも、アドレス欄に貼り付けて Enter キーを押します |
| Mac | `~/Library/Application Support/proxy-workbench` | Finder で Cmd+Shift+G を押し、貼り付けます |
| Linux | AppImage ファイルと同じ場所に、同じ名前で末尾が `.profile` のフォルダー | ファイルとこのフォルダーを一緒にコピーします |

**ご注意。** このフォルダーにはリンクとパスワードが入っています。メールで送ったり、USB メモリーを置き忘れたりしないでください。

## うまくいかないとき

- **フォルダーが見つからない。** Windows のポータブル版を使っていますか？データはプログラムと同じ場所にある `data` フォルダーにあります。そちらをコピーしてください。以前に別の場所を選んだ場合は、アプリの**使い方**に表示されています。
- **新しいパソコンでアプリが空のまま。** フォルダーの場所が違うか、同じ名前のフォルダーの中に入っています。アプリを終了し、表と照らし合わせてから、もう一度やり直してください。
- **アプリにもう一度ログインを求められる。** システムが保存しているログイン情報は古いパソコンに残ります。もう一度入力してください。

うまくいきませんでしたか。AI に尋ねるか、[プロジェクトのサポート](https://github.com/DavidVoitenko/proxy-workbench/discussions)に書いてください。
