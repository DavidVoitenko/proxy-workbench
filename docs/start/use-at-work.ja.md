---
layout: guide
lang: ja
title: "職場で Proxy Workbench を使えますか？"
description: "AGPL-3.0 と GPL-3.0 により商用・社内利用は許可されています。ライセンスの簡単な意味と IT 管理者に確認すべき点です。"
entrance: open
order: 4.8
---

# 職場で Proxy Workbench を使えますか？

[English](use-at-work.md)

はい。Proxy Workbench のオープンソースライセンスは、商用や社内業務を含め、会社での無料利用を許可しています。会社のパソコンに入れたり社内ネットワークで動かしたりする前に、IT 管理者に確認してください。このページは法律上のアドバイスではありません。

## AGPL-3.0 と GPL-3.0 を簡単に言うと

- <b>パソコン用プログラム、Python パッケージ、コンテナー：</b>[AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE)。
- <b>Android アプリ：</b>[GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)（Mihomo エンジンを組み込んでいます）。
- <b>社内利用と商用利用：</b>無料で許可されています。1 つの組織内でコピーを使うことは配布には当たりません（[GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)）。
- <b>社内だけで使う変更：</b>組織の外の誰かが変更版を受け取ったり、ネットワーク経由で使ったりしない限り、変更を公開する必要はありません。
- <b>外部への共有やネットワーク経由の公開：</b>変更したコピーを他人に渡す場合や、AGPL-3.0 の対象で外部の人にネットワーク経由で変更版を使わせる場合は、同じライセンスで変更後のソースコードを提供する必要があります（[AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)）。
- <b>保証はありません。</b>詳しくは[ライセンス](../program/licences.md)をご覧ください。

## 職場のパソコンと会社のデータ

1. <b>先に IT 管理者に確認してください。</b> 社内規定で、アプリのインストール、プロキシや DNS の変更、社内ファイアウォールの回避が制限されていることがよくあります。
2. <b>仕事のデータを他人のサーバーに送らないでください。</b> 無料の公開サーバーやプロキシは見知らぬ人のもので、運営者に開いたサイト名や暗号化されていない通信が見られます（[安全に使えますか？](is-it-safe.ja.md)）。業務には承認済みの社内プロキシか[自分のサーバー](own-server.ja.md)だけを使ってください。
3. <b>セキュリティ確認について。</b> すべての接続先ホストとローカルファイルは[技術プライバシーリファレンス](../privacy-technical.md)に記載されています。自動更新チェックは `PROXY_WORKBENCH_UPDATES=off` でオフにできます。
4. <b>アプリ内でライセンスを読む。</b> パソコンでは<b>使い方 → ライセンス</b>、Android では<b>その他 → ヘルプ → ライセンス</b>を開きます。

お住まいの地域のルールも確認してください：[お住まいの地域で VPN は合法ですか？](is-vpn-legal.ja.md)。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
