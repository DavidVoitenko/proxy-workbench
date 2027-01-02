---
layout: guide
lang: ja
title: "旅行前の準備"
description: "普段のインターネットが使えるうちに、アプリ、サーバーの予備、オフライン用ファイルを保存しておきます。"
entrance: open
order: 35
---

# 旅行前の準備

[English](before-a-trip.md)

旅行先ではダウンロードページや普段のサーバーがブロックされることがあるため、出発前にアプリと動作するサーバーを準備しておきます。

## ワンクリックで旅行用キットを作る

1. <b>ツール</b>を開き、<b>旅行用キット</b>を押します。
2. 渡航先の国、保存形式（<b>ZIP アーカイブ</b>または<b>フォルダ</b>）、必要なインストーラー（Windows、Mac、Linux、Android）を選びます。iPhone を持っている場合は、<b>iPhone 用設定ファイルを追加</b>にチェックを入れたままにします。
3. <b>サイズと内容を表示</b>を押します。ダウンロードを始める前に、合計サイズ、ダウンロードサイズ、検証方法が表示されます。このパソコンにすでに検証済みのインストーラーがある場合は、再ダウンロードせずに再利用します。
4. <b>キットを作成</b>を押します。アプリは次の処理を行います。
   - 選んだ国を優先した署名済みの最新サーバー一覧（`servers/`）と、暗号化された `.pwopen` ファイルを保存します（パスワードは別に表示され、キットの中には保存され<b>ません</b>）。
   - 選んだインストーラーをダウンロードし、リリースの SHA-256 チェックサムと照合して、各ファイルの形式を確認します（`installers/`）。
   - iPhone 用プロファイル（`iphone/`：sing-box JSON と Clash YAML）を追加します。
   - お使いの言語の短いメモ（`README-<lang>.html` と `README-<lang>.txt`）と `SHA256SUMS.txt` を作成します。
5. `.pwopen` のパスワードは別の紙に控えておき、フォルダまたは ZIP を USB メモリやスマホにコピーします。

同じ作成ツールはコマンドラインからも使えます（`XX` は 2 文字の ISO 国コードに置き換えてください）。

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

すでに `.pwpack` ファイルをお持ちの場合（[インターネットなしでアプリを渡す](without-internet.ja.md)）は、`--pack file.pwpack` を指定すると再ダウンロードせずにキットを作成できます。

## 手動で準備する

1. 通常のインターネットが使えるうちに、パソコンと Android スマホの Proxy Workbench を更新します。[ダウンロードページ](https://proxyworkbench.com/download.ja.html)からインストーラーを USB メモリやスマホに保存し、[チェックサムを確認](../program/download-warnings.md)してください。
2. <b>ネット → 国</b>（Android では<b>国</b>）を開き、必要になりそうな国をいくつか確認して、動作するサーバーに星マークを付けると、アプリが最初にそれらを試します（[国を選ぶ](choose-country.ja.md)）。
3. 通常の Wi-Fi で予備を作ります。パソコンでは<b>接続</b>を一度押して<b>了解して接続</b>で無料サーバーを許可すると、アプリが最大 200 台のサーバーを保存します。Android では<b>その他 → 制限されたネットワーク</b>を開き、<b>準備する</b>をタップします（[許可されたサイトしか開けない](allowed-sites-only.ja.md)）。
4. 自分のサーバーがある場合は、<b>自分のプロキシを使う</b>から追加して接続を確認します（[自分のサーバーに接続する](i-have-a-key.ja.md)）。無料サーバーは入れ替わりが激しく、パスワードや銀行の利用には安全ではありません。
5. <b>すべての方法と設定 → アプリを共有 → GitHubが開きませんか？ → オフラインで渡す → ファイルを作る</b>でオフライン用の `.pwopen` バックアップファイルを作成し、パスワードは紙に控えて別に保管します（[インターネットなしでアプリを渡す](without-internet.ja.md)）。
6. カフェやホテルの Wi-Fi で自動保護を使いたい場合は、<b>すべての方法と設定 → 接続を通すサイトを選ぶ → 知らないネットワーク</b>を開き、<b>自分のものとして登録していないネットワークではVPNをオンにする</b>をオンにします。旅行前に現地のルールも確認してください（[お住まいの地域で VPN は合法ですか？](is-vpn-legal.ja.md)）。

## うまくいかないとき

- <b>予備が空、または古くなっている。</b> 出発前に、パソコンでは通常の Wi-Fi で無料サーバーを一度許可し、Android ではもう一度<b>準備する</b>をタップしてください。
- <b>到着後にダウンロードページが開かない。</b> USB メモリや `.pwopen` ファイルからインストールするか、別の端末から Wi-Fi 経由でアプリを共有します（[インターネットなしでアプリを渡す](without-internet.ja.md)）。
- <b>渡航先で VPN の利用が制限されている。</b> 先に現地の法律を確認し、必要な場所ではアプリをオフのままにします（[お住まいの地域で VPN は合法ですか？](is-vpn-legal.ja.md)）。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
