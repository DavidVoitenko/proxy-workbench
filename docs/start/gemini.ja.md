---
layout: guide
lang: ja
title: "VPN を使っても Gemini が利用できない"
description: "サーバーのアドレス、ブラウザーの Cookie、Google アカウントの国を順番に確認します。"
entrance: open
order: 28
---

# VPN を使っても Gemini が利用できない

[English](gemini.md)

VPN に接続していても、Google Gemini に「この国ではサポートされていません」と表示されたり、開けなかったりするときです。

## 順番に確認すること

1. パソコンでは<b>すべての方法と設定</b>、<b>AI サービス用：ChatGPT、Claude、Gemini</b>の順に開き、Gemini にチェックを入れて<b>方法を探して接続</b>を押します（[ChatGPT などの AI サービスが開かない](ai-services.ja.md)）。Android では<b>その他 → AI サービス用</b>を開き、Gemini を選びます。
2. [接続確認ページ](https://proxyworkbench.com/vpn-check.ja.html)でサイト側から見える国を確認し、Google の [Gemini 対応国](https://support.google.com/gemini/answer/13594961)と見比べます。
3. 新しいプライベートウィンドウで `gemini.google.com` を開き、保存された Cookie なしで試します。
4. Google アカウントの国、年齢要件、お支払いプロファイルを確認します。Google は IP アドレスだけでなく、アカウントの国の設定や職場・学校・ファミリー リンクのルールも見ています。移住や引っ越しで登録されている国が間違っている場合は、[Google の国との関連付けフォーム](https://policies.google.com/country-association-form)を確認してください。
5. Gemini のモバイルアプリを使う場合は、対応国の一覧がウェブ版と異なることがあり、Google Play の国にも影響されます。

無料の公開サーバーは、Google にブロックされたり確認を求められたりすることがよくあります。見知らぬ人が運営するサーバー経由で Google のパスワードを入力しないでください（[安全に使えますか？](is-it-safe.ja.md)）。普段からログインするなら、[自分のサーバー](own-server.ja.md)か[自分のプロキシ](own-proxy.ja.md)を使ってください。

## うまくいかないとき

- サーバーが拒否される。<b>別のサーバー</b>を試すか、<b>AI サービス用</b>で別の国を選んでください。
- 職場・学校・管理対象のアカウント。場所や VPN に関係なく、管理者が Gemini を無効にしていることがあります。
- Google から人間かどうかの確認を求められる。ブラウザー上でご自身で完了してください。Proxy Workbench が代わりに解くことはありません。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
