---
layout: guide
lang: ja
title: "ChatGPT などの AI サービスが開かない"
description: "使いたいサービスを選ぶと、アプリが利用できる接続先を探して接続します。"
entrance: open
order: 5
---

# ChatGPT などの AI サービスが開かない

[English](ai-services.md)

AI サービスのページが表示されても、国や接続元のアドレスを理由に利用を断られることがあります。アプリはサービスごとの基準で確認します。「お住まいの国では利用できません」と表示された場合は、開けたことにはなりません。ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney、Mistralに対応しています。

<b>使うボタン：方法を探して接続</b>

## パソコンで

1. Proxy Workbench を開き、左側の<b>ネット</b>を選びます。アプリがまだない場合は、[ダウンロード](https://davidvoitenko.github.io/proxy-workbench/download.ja.html)し、[安全に開く方法](../program/download-warnings.md#if-your-system-warns-about-a-download)を確認してください。
2. <b>すべての方法と設定</b>を押し、続けて<b>AI サービス用：ChatGPT、Claude、Gemini</b>を選びます。
3. 使いたいサービスだけを選び、<b>ここから確認</b>を押します。すべてに<b>使えます</b>と表示されたら、ネットワークが原因ではありません。
4. <b>方法を探して接続</b>を押します。まず自分のサーバーを試し、ほかの人が運営するサーバーを使う前には確認します。
5. <b>接続しました</b>または<b>オン（サーバーなし）</b>と表示されるまで待ち、サービスを開いていつもどおりサインインします。

<img src="../assets/screenshots/open/ai-services.webp" alt="AI サービスの一覧と確認結果" width="440">

## Androidスマホで

1. [Workbench VPN](phone-android.ja.md)で<b>その他</b>、<b>AI サービス用</b>の順にタップします。
2. 使いたいサービスを選びます。アプリがすべてのサービスに使えるサーバーを探して接続します。

## 結果の見方

- <b>使えます。</b> このアドレスからサービスを利用できます。アプリはサインインしないため、アカウントの利用制限までは確認できません。
- <b>このアドレスの国では利用できません。</b> 別の国にあるサーバーが必要です。
- <b>このアドレスは拒否されました。</b> 国の条件は合っていますが、このアドレスがサービスにブロックされています。別のアドレスなら使えることがあります。
- <b>サービス自体が停止中です。</b> 少し待ってから、もう一度試してください。
- <b>判定できません。</b> ブラウザーでサービスを開いて確認してください。

<b>知っておいてください。</b> 別の国から接続しても、サービスの利用条件は変わりません。アカウントが制限されることもあります。OpenAI と Anthropic は利用できる国の一覧を公開しています：[ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries)、[Claude](https://www.anthropic.com/legal/supported-regions)。

## うまくいかないとき

- <b>「アプリにある方法では、これらのサイトを開けませんでした。」</b> 選ぶサービスを減らして、もう一度試してください。拒否したサービスはメッセージに表示されます。
- <b>アプリには「使えます」と出るのに、ブラウザーで人間かどうか聞かれる。</b> ブラウザーでご自身で確認してください。アプリが代わりに確認することはありません。
- <b>使えていたのに、使えなくなった。</b> サービスがそのアドレスをブロックした可能性があります。もう一度<b>方法を探して接続</b>を押してください。
- <b>何度も起きる。</b> こうしたサービスは多くの無料アドレスをブロックします。[自分のプロキシ](own-proxy.ja.md)なら接続が安定しやすく、アドレスも変わりません。
- <b>ターミナルを使いたい。</b> Python パッケージでは、`proxy-workbench unblock check` で接続元から確認し、`proxy-workbench unblock up --auto --for chatgpt --system-proxy` で接続方法を探してブラウザーを接続します。すべてのサービスを対象にする場合は `ai` と入力します。Windows インストーラーでは `proxy-workbench-cli` を使います。

うまくいきませんでしたか。AI に尋ねるか、[プロジェクトのサポート](https://github.com/DavidVoitenko/proxy-workbench/discussions)に書いてください。
