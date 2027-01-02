---
layout: guide
lang: ja
title: "Chrome・Edge・Firefox 向け無料 VPN 拡張機能"
description: "デスクトップ版ソフトのインストールや管理者権限なしで、Chrome、Edge、Brave、Opera、Firefox にオープンソースの拡張機能を読み込めます。"
entrance: open
order: 66
---

# Chrome・Edge・Firefox 向け無料 VPN 拡張機能

[English](free-vpn-browser.md)

Proxy Workbench のブラウザー拡張機能は、このブラウザーだけの通信を確認済み無料プロキシ、自分のプロキシ、またはローカルゲートウェイに通します。無料かつオープンソースで、アカウント登録やデスクトップ版ソフトのインストール、管理者権限は必要ありません。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ja.html">Proxy Workbench をダウンロード</a></p>

## ブラウザー拡張機能の読み込み手順

1. [拡張機能ガイド](extension.ja.md#アーカイブをダウンロード)から利用中のブラウザー用 ZIP アーカイブ（Chrome/Edge/Brave/Opera/Vivaldi/Yandex、または Firefox 109 以降）をダウンロードし、削除や移動をしないフォルダーに展開します。
2. <b>Chrome、Edge、Brave、Opera：</b>`chrome://extensions`（または `edge://extensions`、`brave://extensions`、`opera://extensions`）を開き、<b>デベロッパー モード</b>をオンにして<b>パッケージ化されていない拡張機能を読み込む</b>をクリックし、`manifest.json` があるフォルダーを選びます。
3. <b>Firefox：</b>`about:debugging#/runtime/this-firefox` を開き、<b>一時的なアドオンを読み込む</b>をクリックして `manifest.json` を選びます（Firefox を閉じると一時アドオンは消えるため、再起動後はもう一度読み込んでください）。
4. 拡張機能のアイコンをクリックし、<b>確認済み無料プロキシ</b>（または<b>自分のプロキシ</b> / <b>ローカルゲートウェイ</b>）と<b>国</b>を選んで<b>接続</b>を押します。
5. 初回のみ無料プロキシの警告を読み、バッジが <b>ON</b> になるまで待ちます。使い終わったら<b>切断</b>を押してください。

無料プロキシは他人が運営しており、`https://` と `wss://` のみを通します（選択したサイトでは暗号化されていない `http://` はブロックされます）。パスワードの入力や銀行の利用には使わないでください（[安全に使えますか？](is-it-safe.ja.md)）。<b>このサイトのみ</b>、<b>このタブのみ</b>（Firefox）、<b>リストにあるサイトのみ</b>、<b>プロキシを使わないサイト</b>、<b>接続中は WebRTC を制限</b>も選べます（[詳しいガイド](extension.ja.md)）。

## パソコン内のほかのアプリも保護されますか？

いいえ。ブラウザー拡張機能はそのブラウザーだけのプロキシであり、端末全体の VPN ではありません。ほかのブラウザーやデスクトップアプリは直接接続します。パソコン全体で使うには、デスクトップ版アプリをインストールしてください（[接続ガイド](connect.ja.md)、[パソコン全体](whole-computer.ja.md)）。

## Chrome ウェブストアや Firefox Add-ons にまだない理由

拡張機能はまだブラウザーのストアに公開されていないため、公式の ZIP アーカイブから手動で読み込みます。更新は自動では届きません。新しいアーカイブをダウンロードし、同じフォルダーのファイルを置き換えて、拡張機能のカードを再読み込みしてください。

## Mac の Safari では使えますか？

どちらのアーカイブも Safari では動きません。Safari には別のネイティブ拡張機能と Apple の署名が必要なためです。代わりに Mac 版デスクトップアプリを入れてください。Safari はそのシステムプロキシをそのまま自動で使います（[Mac の Safari ガイド](safari-mac.ja.md)）。

## うまくいかないとき

- <b>デベロッパー モードをオンにできない。</b> 会社や学校のポリシーで、このブラウザーへの手動拡張機能の追加が制限されています。
- <b>12 回試しても動くプロキシが見つからない。</b> 別の国を選ぶか、<b>リストを更新</b>をクリックするか、時間をおいて試してください。
- <b>銀行やローカルサイトが開けない。</b> そのドメインを<b>プロキシを使わないサイト</b>に追加し、<b>保存</b>をクリックしてください。
- <b>GitHub やミラーがブロックされている。</b> 代わりに<b>自分のプロキシ</b>または<b>ローカルゲートウェイ</b>モードを使ってください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
