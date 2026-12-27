---
layout: guide
lang: ja
title: "iPhone に合った 1 つの方法を選ぶ"
description: "短い質問に最大 3 つ答えるだけで、iPhone や iPad でブロックされたサイトを開く分かりやすい方法と全手順を表示します。"
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone に合った 1 つの方法を選ぶ

[English](iphone.md)

App Store に当プロジェクト独自のアプリはありません。無料の sing-box に当プロジェクトのプロファイルを追加するか、端末内蔵の VPN を使います。第三者が運営するサーバーについては責任を負いかねます。

[sing-box · 設定を切り替えられるプロファイル](iphone-auto-switch.ja.md) · [アプリもApp Storeも使わない方法](iphone-built-in-vpn.ja.md) · [Proxy Workbenchをホーム画面に追加](iphone-home-screen.ja.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>無料サーバーについて：</strong>ほかの人が運営しているため、開いたサイトが運営者に見えます。無料サーバー経由で銀行を開いたり、パスワードを入力したりしないでください。</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="質問 {done} / {total}" data-done-label="おすすめの方法が決まりました" data-next-tpl="{way}を試す" data-announce-tpl="おすすめの方法：{way}" data-reset-announce="回答をリセットしました。最初の質問から始めてください。" markdown="1">
<section class="iphone-picker plate" aria-label="iPhone に合う方法を選ぶ" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">質問 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>最初からやり直す</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>近くにパソコンがありますか？</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">はい</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">いいえ</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>自分のキーやサーバーを持っていますか？</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">はい</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">いいえ</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">何のことか分からない</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>何を開きたいですか？</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">ブラウザーのサイト</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">すべてのアプリ</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">上の回答をタップすると次の手順が表示されます。</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="一覧つきの Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>いちばん合う方法</span></p>

## ワンタップで Hiddify に一覧を追加する

パソコンなしで、iPhone や iPad のすべてのアプリで使えます。App Store の無料アプリを 1 つ入れ、公開サーバー一覧（3 時間ごとに確認）を追加します。

1. [App Store](https://apps.apple.com/app/id6596777532) から <b>Hiddify Proxy & VPN</b>（開発元：Holistic Resilience）をインストールします。無料で、iOS または iPadOS 15.5 以降が必要です。
2. Hiddify を開きます。初回起動時は、<b>Region</b> で今いる国を選び（一覧になければ <b>Other</b>）、<b>Start</b> をタップします。
3. iPhone で下のワンタップボタンをタップして全サーバー一覧を追加します（または[サーバーページ](https://proxyworkbench.com/servers.ja.html)を開き、自分の国以外の行にある <b>Hiddify</b> をタップします）。Hiddify を開くことを許可します。

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">一覧を Hiddify に追加</a></p>

4. Hiddify に <b>Add profile?</b> と表示されたら <b>OK</b> をタップし、一覧が追加されるまで待ちます。
5. 大きな丸い <b>Tap to connect</b> ボタンをタップします。Hiddify が自動でいちばん速いサーバーを選びます。
6. iPhone から VPN 構成の確認が出たら<b>許可</b>をタップし、パスコードを入力します。この操作は最初の 1 回だけです。
7. <b>Connected</b> と表示されるのを待ち、必要なサイトやアプリを開きます。

まだサイトが開かない場合は、Hiddify が自分の国のサーバーを選んだ可能性があります。大きなボタンの下のサーバーカードをタップし、別の国のサーバーを選んでください。

ワンタップリンクが動かない場合は、[サーバーページ](https://proxyworkbench.com/servers.ja.html)を開いて<b>リンクをコピー</b>（または隣の<b>ミラー</b>リンクを長押ししてコピー）をタップし、Hiddify の右上 <b>+</b>、<b>Clipboard</b> の順にタップします。あとで新しい一覧を取得するには、プロファイルカードの 2 本の矢印のボタンをタップします。Hiddify はほかの人が作っており、このプロジェクトは管理していません。

<div class="caution" role="note"><p>これらの無料サーバーはほかの人が運営しており、開いたサイトが運営者に見えます。パスワードを入力したり、銀行を開いたりしないでください。</p></div>

詳しい手順：[パソコンなしでiPhoneに無料VPNを設定する](iphone-without-computer.ja.md)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">うまくいきませんか？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">次の方法を試す</button>
    <button type="button" class="station iphone-prev" hidden>前の方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.ja.html" hidden>ヘルプガイドを開く</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>いちばん合う方法</span></p>

## Karing（Hiddify が動かないときの 2 つ目のアプリ）

App Store に Hiddify がない場合、接続できない場合、または下の iPhone ショートカット自動化を使いたい場合は <b>Karing</b> を使います。Karing は無料です（開発元：Supernova Nebula LLC、iOS または iPadOS 15.0 以降）。

1. App Store から [Karing](https://apps.apple.com/app/id6472431552) をインストールします。
2. iPhone で[サーバーページ](https://proxyworkbench.com/servers.ja.html)を開き、使いたい国の行（自分の国以外）で<b>リンクをコピー</b>をタップします。GitHub が開かない場合は、隣の<b>ミラー</b>リンクを長押ししてコピーします。
3. Karing を開き、<b>Accept & Continue</b> をタップします。言語を選んで右上の <b>Next</b> をタップします。<b>Country Or Region</b> で今いる場所を選びます。ほかは何も変えずに <b>Next</b> をタップし、最後の画面で <b>Done</b> をタップします。一覧を追加するメニューが自動で開きます。
4. <b>Import From Clipboard</b> をタップし、iPhone に確認されたらペーストを許可します。
5. <b>Add Profile Link</b> 画面ではアドレスがすでに入力されています。<b>Remark</b> が空欄なら好きな名前を入力します。右上のチェックマークをタップし、<b>Added successfully</b> と表示されたら <b>Ok</b> をタップします。
6. 左上の矢印でメイン画面に戻り、下の赤い盾の丸いボタンをタップします。iPhone から VPN 構成の確認が出たら<b>許可</b>をタップし、パスコードを入力します。
7. 盾が緑色になったら、必要なサイトやアプリを開きます。

VPN をオフにするには、同じ盾をタップします。Karing は 12 時間ごとに自動で一覧を更新します。手動で更新するには、<b>My Profiles</b> を開いて矢印付きの雲をタップします。有料の似たアプリを入れないよう、App Store で開発元名（Supernova Nebula LLC）を確認してください。

<div class="caution" role="note"><p>これらの無料サーバーはほかの人が運営しており、開いたサイトが運営者に見えます。パスワードを入力したり、銀行を開いたりしないでください。</p></div>

詳しい手順：[パソコンなしでiPhoneに無料VPNを設定する](iphone-without-computer.ja.md#app-storeにhiddifyがない場合)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">うまくいきませんか？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">次の方法を試す</button>
    <button type="button" class="station iphone-prev" hidden>前の方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.ja.html" hidden>ヘルプガイドを開く</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="自分のキー" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>いちばん合う方法</span></p>

## 自分のキーやサーバー

すでにサーバーリンク（`vless://`、`vmess://`、`ss://`、`trojan://`、`hysteria2://`、`tuic://`、`anytls://`、`wireguard://`）または `https://` サブスクリプションを持っている場合は、iPhone に直接追加します。パソコン不要で、外出先でも使えます。

1. 最初の文字から最後の文字まで行全体をコピーします。
2. [App Store](https://apps.apple.com/app/id6596777532) から <b>Hiddify Proxy & VPN</b>（開発元：Holistic Resilience）をインストールします。App Store にない場合は、[Karing](https://apps.apple.com/app/id6472431552)（開発元：Supernova Nebula LLC）をインストールします。
3. Hiddify では右上の <b>+</b>、<b>Clipboard</b> の順にタップします（確認されたらペーストを許可します）。Karing では <b>My Profiles</b>（または追加メニュー）を開き、<b>Import From Clipboard</b> をタップして、<b>Remark</b> が空欄なら名前を入力し、右上のチェックマークをタップします。
4. 大きな接続ボタン（Karing では丸い盾）をタップします。iPhone から VPN 構成の確認が出たら<b>許可</b>をタップし、パスコードを入力します。
5. 必要なサイトやアプリを開きます。

<b>ログイン名とパスワード付きの有料プロキシがある、またはパソコンに QR コードを作らせたい場合：</b>パソコンで Proxy Workbench を開き、<b>ネット</b>を選んで<b>自分のプロキシを使う</b>を押し、行を貼り付けて<b>確認して接続</b>を押します。次に<b>すべての方法と設定</b>、<b>スマートフォン、テレビ、ゲーム機、ルーターを接続</b>、<b>iPhone</b>、<b>自分のサーバーで</b>の順に押します。iPhone のカメラでコードを読み取り、ページの手順に従います。

リンクは秘密にしてください。知っている人は誰でもそのサーバーを使えます。ホスティング会社やプロキシ販売元には通信先が見えます。ガイド：[自分のサーバーを接続](i-have-a-key.ja.md) · [自分のプロキシで接続](own-proxy.ja.md) · [自分のサーバーを用意する](own-server.ja.md)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">うまくいきませんか？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">次の方法を試す</button>
    <button type="button" class="station iphone-prev" hidden>前の方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.ja.html" hidden>ヘルプガイドを開く</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="同じ Wi-Fi のパソコン" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>いちばん合う方法</span></p>

## 同じ Wi-Fi のパソコン経由（QR コード 1 つ）

iPhone にアプリは必要ありません。パソコンを起動したままにし、自宅 Wi-Fi 越しに VPN 接続を Safari やほとんどのアプリと共有します。Proxy Workbench がまだない場合は、[パソコン用をダウンロード](https://proxyworkbench.com/download.ja.html)してください。

1. パソコンで Proxy Workbench を開き、<b>ネット</b>を選んで<b>接続</b>を押し、<b>接続しました</b>と表示されるまで待ちます。
2. <b>すべての方法と設定</b>、<b>スマートフォン、テレビ、ゲーム機、ルーターを接続</b>、<b>iPhone</b>、<b>アプリなしで、この Wi-Fi 経由</b>の順に押します。QR コードが表示されます。
3. iPhone のカメラをコードに向け、ページを開きます。ページ上の<b>アドレスをコピー</b>をタップします。
4. iPhone で<b>設定 → Wi-Fi</b>を開き、自分のネットワークの横にある「i」をタップします。
5. いちばん下の<b>プロキシを構成</b>を開き、<b>自動</b>を選んで、<b>URL</b> にアドレスを貼り付け、<b>保存</b>をタップします。
6. スマホのページに戻り、<b>確認</b>をタップします。

<b>知っておくこと：</b>通話、ゲーム、メール、一部のメッセージアプリはパソコンを通りません（Telegram には同じページに専用ボタンがあります）。同時に最大 8 台接続できます。パソコンが切れるか、約 1 分半接続が途切れると、iPhone は知らせずに直接インターネットへ切り替わります。<b>使い終わったら、プロキシを構成をオフに戻してください。</b>パソコンが切れている間にサイトが止まるのを防げます。

<div class="caution" role="note"><p>パソコンが無料サーバーを使っている場合、ほかの人が運営しており、開いたサイトが運営者に見えます。パスワードを入力したり、銀行を開いたりしないでください。</p></div>

詳しい手順：[iPhoneを接続する3つの方法](phone-iphone.ja.md#2-アプリなしでこのwi-fiを使う)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">うまくいきませんか？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">次の方法を試す</button>
    <button type="button" class="station iphone-prev" hidden>前の方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.ja.html" hidden>ヘルプガイドを開く</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="ホームゲートウェイ" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>いちばん合う方法</span></p>

## ホームゲートウェイ（すべてのアプリ、iPhone にアプリ不要）

自宅で常時起動し、ルーターに Ethernet ケーブルでつながった Linux パソコン向けです（Docker を動かせる NAS、Raspberry Pi、ミニパソコン。[必要な条件](home-gateway.ja.md#will-it-fit-me)を参照）。Linux パソコンの Wi-Fi は使えず、Windows や Mac の Docker では自宅ネットワーク内でコンテナーに独自アドレスを与えられません。iPhone には何もインストールせず、自宅 Wi-Fi にいる間はすべてのアプリの IPv4 通信がゲートウェイを通ります（迂回を防ぐため、ルーターで IPv6 をオフにしてください）。

1. [compose.gateway.yml](../../compose.gateway.yml) を Linux マシンのフォルダーにダウンロードします。
2. `ip route` の値を使って、同じフォルダーに `.env` ファイルを作成します（値はシングルクォートで囲みます）。

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   自分のキーやサブスクリプションがある場合は、`PW_VPN_KEY='...'` に設定して `PW_VPN_STRANGERS` を削除してください。
3. コンテナーを起動します：`docker compose -f compose.gateway.yml up -d`。
4. `docker compose -f compose.gateway.yml ps` が `healthy` と表示されるまで待ちます。
5. iPhone 用の正確な数値を表示します。

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   ルーターが IPv6 を配っている場合は、先にルーター設定で IPv6 をオフにしてください。そうしないと通信の一部が VPN をすり抜けます。

6. iPhone で<b>設定 → Wi-Fi</b>を開き、自宅ネットワークの横にある「i」をタップします。<b>IP を構成</b>を開いて<b>手動</b>を選び、上の出力から <b>IP アドレス</b>、<b>サブネットマスク</b>、<b>ルーター</b>を入力して<b>保存</b>をタップします。次に<b>DNS を構成</b>を開いて<b>手動</b>を選び、古い DNS 項目を削除して出力の <b>DNS</b> アドレスを追加し、<b>保存</b>をタップします。

外出するときや通常のインターネットに戻したいときは、<b>IP を構成</b>と<b>DNS を構成</b>を<b>自動</b>に戻します。VPN サーバーが応答しない場合、IPv4 通信は直接出ていかずに停止します（ルーターで IPv6 をオフにしていれば、直接出ていく通信はありません）。

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> では、ほかの人がサーバーを運営しており、開いたサイトが運営者に見えます（一覧にある銀行、決済サービス、販売者アカウント、公的機関のサイトは、アドレスを隠す設定をオンにしない限り直接接続されます）。無料サーバー経由でパスワードを入力したり、銀行を開いたりしないでください。</p></div>

詳しい手順：[家全体の VPN：ゲーム機、テレビ、iPhone](home-gateway.ja.md)。

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">うまくいきませんか？</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">次の方法を試す</button>
    <button type="button" class="station iphone-prev" hidden>前の方法</button>
    <a class="iphone-alt-link" href="it-does-not-work.ja.html" hidden>ヘルプガイドを開く</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## 自動でオンにする

Apple の<b>ショートカット</b>アプリと <b>Karing</b> を使うと、指定したアプリを開いたときに iPhone で自動で VPN を始められます。iOS に VPN 構成を保存させるため、最初に 1 回だけ Karing 内で手動接続してください。

1. iPhone で<b>ショートカット</b>アプリを開き、下の<b>オートメーション</b>タブに移動します。
2. <b>+</b> をタップして新しいオートメーションを作り、<b>アプリ</b>を選びます。
3. 対象のアプリを選び、<b>開いているとき</b>にチェックを入れたまま、<b>すぐに実行</b>を選んで<b>次へ</b>をタップします。
4. <b>新規の空のオートメーション</b>をタップし、<b>Karing</b> を検索して VPN 切り替えアクションを追加し、<b>オン</b>スイッチをオンにします。
5. <b>完了</b>をタップします。これでそのアプリを開くと Karing に接続を依頼します。アプリを閉じたときに VPN をオフにしたい場合は、<b>閉じているとき</b>と同じスイッチのオフで 2 つ目のオートメーションを作ります。

<b>常に接続したままにする（オンデマンド接続）：</b>Karing は iOS の<b>オンデマンド接続</b>にも対応しています。<b>設定 → VPN</b> を開き、<b>Karing</b> の横の「i」をタップして<b>オンデマンド接続</b>をオンにします（または Karing 内の <b>Always keep connected</b> をオンにします）。

<b>Hiddify について：</b>Hiddify の iOS トンネルはアプリ内から起動するため、アプリを開いたときに VPN を開始する iOS ショートカットアクションはありません（設定にあるのは切断後に再接続する <b>Always-on VPN</b> のみです）。特定のアプリを開いたときに VPN を開始したい場合は、<b>Karing</b> を使ってください。一部の iOS バージョンでは Karing のショートカット切り替えで状態が更新されないことがあります。その場合は Karing 内で盾をオンにしてください。

</section>

ほかの iPhone ガイド：[5 つの無料アプリすべて](iphone-apps.ja.md) · [古い iPhone（iOS 12–14）](iphone-old.ja.md) · [Wi-Fi やアプリごとの自動起動](iphone-auto-vpn.ja.md) · [1 つのアプリだけ VPN を除外](iphone-exclude-app.ja.md) · [iOS アップデート後の不具合](iphone-after-update.ja.md) · [暗号化 DNS と Wi-Fi プロキシ](iphone-dns-proxy.ja.md)。

うまくいきませんでしたか？AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
