---
layout: guide
lang: ja
title: "パソコンなしでiPhoneに無料VPNを設定する"
description: "App Storeの無料アプリに公開サーバー一覧をワンタップで追加し、iPhoneやiPadでブロックされたサイトを開きます。"
entrance: open
order: 14
---

# パソコンなしでiPhoneに無料VPNを設定する

[English](iphone-without-computer.md)

App Storeに当プロジェクト独自のアプリはありません。無料のsing-boxアプリをインストールして当プロジェクトのプロファイルを追加するか、端末内蔵のVPNを使います。公開サーバーはほかの人が運営しています。当プロジェクトでは責任を負いません。

[sing-box · 設定を切り替えられるプロファイル](iphone-auto-switch.ja.md) · [アプリもApp Storeも使わない方法](iphone-built-in-vpn.ja.md) · [Proxy Workbenchをホーム画面に追加](iphone-home-screen.ja.md)

## sing-box

Safariで[iPhone用VPNのページ](https://proxyworkbench.com/iphone.ja.html)を開きます。

1. 「**App Storeからsing-boxをインストール**」をタップします。すでにインストール済みなら次に進みます。
2. 「**すべての国**」のままにするか、「**国を選ぶ**」をタップします。「**sing-boxに追加**」→「**開く**」の順にタップし、プロファイルの追加を承認します。sing-boxで「**Import**」、続けて「**Create**」をタップします。
3. 初回はsing-boxで「**Install Network Extension**」→「**許可**」の順にタップし、iPhoneのパスコードを入力します。新しいプロファイルを選び、▶︎をタップします。設定ページで「**VPNを確認**」をタップします。

切断するにはsing-boxでVPNをオフにします。再接続される場合は、VPN設定で「オンデマンド接続」もオフにします。

[iPhone に合った 1 つの方法を選ぶ](iphone.ja.md) · [タブレット用 VPN：Android と iPad](tablet.ja.md)

これらのサーバーはほかの人が運営しているため、どのサイトを開いたかが運営者にわかります。サーバー経由でパスワードを入力したり、銀行を開いたりしないでください。

## Hiddifyで設定する

1. [App Store](https://apps.apple.com/app/id6596777532)から**Hiddify Proxy & VPN**（開発元：Holistic Resilience）をインストールします。無料で、iOSまたはiPadOS 15.5以降が必要です。
2. Hiddifyを開きます。初回起動時に、**Region**で今いる国を選び（一覧になければ**Other**）、**Start**をタップします。
3. iPhoneで[サーバーページ](https://proxyworkbench.com/servers.ja.html)を開き、**国**の表までスクロールします。自分の国以外の行にある**Hiddify**をタップし、アプリを開くことを許可します。
4. Hiddifyに **Add profile?** と表示されます。**OK**をタップし、一覧が追加されるまで待ちます。
5. 大きな丸い**Tap to connect**ボタンをタップします。Hiddifyが自動でいちばん速いサーバーを選びます。
6. iPhoneからVPN構成の追加について確認が出たら、**許可**をタップし、iPhoneのパスコードを入力します。この操作は最初の1回だけです。
7. **Connected**と表示されるのを待ち、さっきまで開けなかったサイトを開きます。

VPNをオフにするには、同じ大きなボタンをタップします。無料サーバーは長くは持ちません。サイトが開かなくなったら、プロファイルカードの2本の矢印のボタンをタップすると、Hiddifyが最新の一覧を取得します。

## App StoreにHiddifyがない場合

表示されるアプリはAppleアカウントの国によって異なります。Hiddifyが見つからない場合は、**Karing**（開発元：Supernova Nebula LLC、無料、iOSまたはiPadOS 15.0以降）を使ってください。

1. App Storeから[Karing](https://apps.apple.com/app/id6472431552)をインストールします。次に[サーバーページ](https://proxyworkbench.com/servers.ja.html)を開き、使いたい国の行にある**リンクをコピー**をタップします。
2. Karingを開き、**同意して続行**（Accept & Continue）をタップします。言語を選び、右上の**次へ**（Next）をタップします。**国または地域**（Country Or Region）で今いる場所を選びます。ほかは何も変えずに**次へ**をタップし、最後の画面で**完了**（Done）をタップします。一覧を追加するメニューが自動で開きます。
3. **クリップボードからインポート**（Import From Clipboard）をタップし、iPhoneから確認が出たらペーストを許可します。
4. **プロファイルリンクを追加**（Add Profile Link）の画面には、すでにアドレスが入力されています。**備考**（Remark）が空欄の場合は、好きな名前を入力します。右上のチェックマークをタップし、**追加に成功しました**（Added successfully）と表示されたら**OK**をタップします。
5. 左上の矢印をタップしてメイン画面に戻り、下にある赤い盾の丸いボタンをタップします。iPhoneからVPN構成の追加について確認が出たら、**許可**をタップし、iPhoneのパスコードを入力します。
6. 盾が緑色になったら、さっきまで開けなかったサイトを開きます。

VPNをオフにするには、同じ盾をタップします。Karingは12時間ごとに自動で一覧を更新します。

## うまくいかないとき

- **サーバーページのHiddifyリンクを押しても何も開かない。** 同じ行の**リンクをコピー**をタップします。次にHiddifyの右上にある **+** をタップし、**Clipboard**をタップします。iPhoneからペーストを許可するか聞かれたら、許可します。
- **プロファイルの追加に失敗したと表示される。** サーバーページの**リンクをコピー**の隣に、別アドレスで同じ一覧を開ける**ミラー**のリンクがあります。そのリンクを長押ししてコピーし、代わりにアプリへ追加します。
- **接続中のまま終わらない、または以前は使えたのに止まった。** 一覧にある無料サーバーが使えなくなっている可能性があるため、最新の一覧を取得します。Hiddifyではプロファイルカードの2本の矢印のボタンをタップします。Karingでは**マイプロファイル**（My Profiles）を開き、矢印付きの雲のアイコンをタップします。変わらない場合は、別の国のリンクをコピーし、同じように追加してください。Karingでは、**備考**に別の名前を入力します。
- **接続済みなのにサイトが開かない。** 自分で別のサーバーを選んでみます。Hiddifyでは大きなボタンの下にあるサーバーカードをタップします。Karingではいちばん下にあるサーバーの行をタップします。
- **App StoreにHiddifyもKaringもない。** 利用できるかどうかはAppleアカウントの国によって異なります。パソコンが使える場合は、アプリを一切使わない方法も含めた[パソコンを使う3つの方法](phone-iphone.ja.md)を試してください。
- **アプリに料金を求められる。** Hiddify Proxy & VPNもKaringも無料です。偽物があるため、App Storeの開発元名（HiddifyはHolistic Resilience、KaringはSupernova Nebula LLC）を確認してください。

関連ガイド：[設定を切り替えられるプロファイル](iphone-auto-switch.ja.md) · [5 つの無料アプリの表](iphone-apps.ja.md) · [古い iPhone のガイド](iphone-old.ja.md) · [iOS アップデート後の対処](iphone-after-update.ja.md)。

うまくいきませんでしたか？AIに尋ねるか、[Telegram](https://t.me/david1799)または[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)でプロジェクトに連絡してください。
