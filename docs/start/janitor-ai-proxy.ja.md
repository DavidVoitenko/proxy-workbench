---
layout: guide
lang: ja
title: "Janitor AI のプロキシ：ネットワークプロキシではなくモデルアドレス"
description: "IP:port のプロキシが Janitor AI の Proxy タブに合わない理由と、代わりに入力する内容。"
entrance: open
order: 6.5
---

# Janitor AI のプロキシ：ネットワークプロキシではなくモデルアドレス

[English](janitor-ai-proxy.md)

「Janitor AI 用プロキシ」を検索して `IP:port` のアドレスが出てきたり、Proxy Workbench の `127.0.0.1` を Janitor AI の <b>Proxy</b> タブに貼り付けてエラーになったりしたときの説明です。

Janitor AI（<b>API Settings → Proxy</b>）でいう <b>Proxy</b> とは、HTTP や SOCKS5 のネットワークプロキシではなく、<b>OpenAI 互換の AI モデル API アドレス</b>（OpenRouter などのモデルサービスの `https://` URL）のことです。

1. ネットワーク接続とモデル URL は分けて考えます。Janitor AI のサイト自体が開かない場合は、先に Proxy Workbench の[ボタン 1 つ](connect.ja.md)でブラウザーをつなげてください。`127.0.0.1` やネットワークプロキシは Janitor AI の設定に貼り付け<b>ないで</b>ください。
2. OpenAI 互換のチャット補完 API を持つ公式 AI モデル事業者（たとえば [OpenRouter](https://openrouter.ai/) や信頼できる別のサービス）を選び、アカウントで API キーを作成します。このキーは秘密にしてください。
3. 事業者のモデル一覧から、1 文字も変えずに正確な <b>Model Name</b>（モデル ID）をコピーします。
4. Janitor AI のチャットでメニュー → <b>API Settings → Proxy</b> を開き、設定を追加して次を入力します。
   - <b>Model Name</b>：手順 3 でコピーした正確なモデル ID。
   - <b>Proxy URL</b>（API URL）：事業者のチャット補完エンドポイント（OpenRouter の場合は `https://openrouter.ai/api/v1/chat/completions`、後ろに余計な文字を付けない）。
   - <b>API Key</b>：手順 2 の API キー。
5. <b>Save Settings</b> を押し、<b>ブラウザーのタブを再読み込み</b>（`F5`）します。再読み込みしないと、新しい設定が無視されることがあります。

## うまくいかないとき

- <b>エラー `401` または `403`。</b> 余分なスペースを含めずに API キーを貼り直し、事業者のアカウントで有効になっているか確認してください。
- <b>エラー `404` またはモデルが見つからない。</b> URL の末尾が `/chat/completions`（OpenRouter の場合）になっているか、モデル ID が事業者のページと完全に一致しているか確認してください。
- <b>エラー `429`（レート制限）。</b> 無料モデル枠には厳しいリクエスト制限があります。少し待つか別のモデル ID を選んでください。
- <b>Janitor AI のサイト自体が開かない。</b> [ChatGPT などの AI サービスが開かない](ai-services.ja.md)または[サイトやメッセージアプリが開かない](site-does-not-open.ja.md)をご覧ください。信頼できない無料プロキシ経由で有料 API キーを送らないでください（[安全に使えますか？](is-it-safe.ja.md)）。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
