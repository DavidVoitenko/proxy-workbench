---
layout: guide
lang: ja
title: "VPN なしで各国の価格を比べる"
description: "VPN なしで地域ごとの価格を公開している公式ストアとヘルプページのリンク集です。"
entrance: proxies
order: 24.5
---

# VPN なしで各国の価格を比べる

[English](prices-across-countries.md)

公開価格を確かめるためだけに VPN を設定したくはないけれど、ほかの国でアプリ、サブスクリプション、端末がいくらか知りたい。多くのサービスが地域別ストアや価格ルールをそのまま公開しています。

1. ログイン中のアカウントや Cookie で請求先の国に固定されないよう、ブラウザーのプライベートウィンドウ（シークレットウィンドウ）を開きます。
2. VPN なしで開ける公式ページを確認します。
   - <b>Apple</b>：[国または地域を選択](https://www.apple.com/choose-country-region/) および [Apple Account の地域ルール](https://support.apple.com/en-us/102400)。
   - <b>Spotify</b>：[国または地域を選択](https://www.spotify.com/select-your-country-region/) および [国または地域の設定](https://support.spotify.com/us/article/country-region-settings/)。
   - <b>Netflix</b>：[プランと料金](https://help.netflix.com/en/node/24926)（ヘルプページ下部の国選択を使用）。
   - <b>Steam</b>：[ストアの国のルール](https://help.steampowered.com/en/faqs/view/2B3F-DAEF-846B-A0E8) および [Steamworks 価格設定の概要](https://partner.steamgames.com/doc/store/pricing)。
   - <b>Google Play と YouTube</b>：[Google Play の国のルール](https://support.google.com/googleplay/answer/7431675) および [YouTube Premium](https://support.google.com/youtube/answer/6307365)。
3. ほかのショップでも、VPN やプロキシをオンにする前に、ページ下部の国・通貨セレクターを探してください。
4. それでもアクセス元の国（IP アドレス）によって価格が表示されない公開ストアページを複数の国でまとめて比べたい場合は、Proxy Workbench の[同じページを各国から見る](../proxies/page-from-countries.md)を使ってください。
5. 表示された金額をそのまま信じる前に、購入確定画面のルールを確認してください。表示価格に税金、送料、銀行の為替手数料が含まれない場合があり、デジタルストアでは通常、現地の支払い方法が必要で国変更の回数も制限されています。

## うまくいかないとき

- <b>自分の国のページにリダイレクトされ続ける。</b> Cookie を削除するか、ログインせずにプライベートウィンドウで開いてください。
- <b>「同じページを各国から見る」で価格が表示されない。</b> スクリプトを実行せずに最初の HTML を読む仕組みです。ブラウザーで開くか、[region-run](../proxies/region-report.md)をご覧ください。
- <b>他国の価格での支払いをストアが拒否する。</b> 公開価格が見えても、その国で購入できるとは限りません。各ストアの地域・支払いルールに従ってください。

うまくいきませんでしたか。AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
