---
layout: guide
lang: ja
title: "VPN をオフにする・削除する方法"
description: "iPhone、Android、Windows、Mac で VPN をオフにしたり削除したりする方法と、インターネットにつながらなくなったときの戻し方です。"
entrance: both
order: 6
---

# VPN をオフにする・削除する方法

[English](turn-off-vpn.md)

VPN をオフにしても、アプリや設定は端末に残ります。削除すると消えます。有料プランはどちらの場合も続くため、[解約方法](cancel-vpn-subscription.ja.md)も確認してください。職場や学校の端末の場合は、先に管理者に確認してください。

## iPhone と iPad

1. <b>設定 → 一般 → VPNとデバイス管理</b>を開きます。
2. オフにするには、そこで接続を切ります。
3. 削除するには、VPN の横の「i」をタップし、<b>VPNを削除</b>をタップして確定します（[Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)）。
4. VPN アプリも削除します。アイコンを長押しし、<b>アプリを削除</b>を選んで削除します（[Apple](https://support.apple.com/en-us/101550)）。

## iPhone で VPN が勝手にオンになる

- <b>オンデマンド接続。</b> VPN の横の「i」をタップします。<b>オンデマンド接続</b>が表示されている場合はオフにします。
- <b>アプリ。</b> VPN アプリが VPN を自動で追加し直すことがあります。アプリ内の自動接続をオフにするか、アプリを削除してください。
- <b>プロファイル。</b> <b>設定 → 一般 → VPNとデバイス管理</b>で不要なプロファイルをタップし、<b>プロファイルを削除</b>をタップして iPhone を再起動します。プロファイルと一緒に追加された設定やアプリも消えます（[Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)）。

## Android

1. <b>設定 → ネットワークとインターネット → VPN</b>を開きます。項目名は機種によって異なるため、見つからない場合は設定内で「VPN」と検索してください。
2. VPN の横の歯車アイコンをタップしてオフにします。<b>常時接続 VPN</b>がオンになっていれば、それもオフにします。
3. 削除するには、<b>削除</b>をタップします（[Google](https://support.google.com/android/answer/9089766)）。
4. アプリと一緒に追加された場合は、<b>Google Play</b>でプロフィールアイコン、<b>アプリとデバイスの管理</b>、<b>管理</b>の順にタップし、アプリを選んで<b>アンインストール</b>をタップします（[Google](https://support.google.com/googleplay/answer/13627402)）。

## Windows

1. オフにするには、タスクバーのネットワークアイコンをクリックし、VPN をオフにします。同じ VPN は<b>設定 → ネットワークとインターネット → VPN</b>にもあります（[Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)）。
2. 専用のアプリがある VPN の場合は、<b>設定 → アプリ → インストールされているアプリ</b>を開き、そのアプリを見つけて 3 点メニューから<b>アンインストール</b>を選びます（[Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)）。
3. 手動で Windows に追加した接続は PowerShell で削除できます。`Get-VpnConnection` で名前を確認し、`Remove-VpnConnection -Name "the name"` で削除します（[Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)）。

## Mac

1. <b>システム設定</b>を開き、左側の<b>VPN</b>をクリックします。スイッチをオフにします。
2. 削除するには、横の「i」をクリックして<b>構成を削除</b>を選びます（[Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)）。同じ画面に<b>オンデマンド接続</b>があるため、VPN が勝手にオンに戻る場合はオフにしてください。
3. プロファイルの場合は、<b>システム設定 → 一般 → デバイス管理</b>で選んで削除します（[Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)）。
4. アプリの場合は、専用のアンインストーラーがあれば実行し、なければ<b>アプリケーション</b>フォルダからゴミ箱へドラッグします（[Apple](https://support.apple.com/en-us/102610)）。

## VPN の後にインターネットがつながらない

VPN を使ったあと、プロキシや DNS の設定がそのまま残ることがあります。まずパソコンを再起動し、それでも直らない場合はここを確認してください。職場のパソコンでは、これらの設定が意図的に入っていることがあります。

- <b>Windows のプロキシ。</b> <b>設定 → ネットワークとインターネット → プロキシ</b>で、<b>プロキシ サーバーを使う</b>の横の<b>セットアップ</b>を押し、オフにして<b>保存</b>を押します。<b>セットアップ スクリプトを使う</b>でも同じ操作を行います（[Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)）。
- <b>Windows の DNS。</b> <b>設定 → ネットワークとインターネット → Wi-Fi</b>または<b>イーサネット</b>で接続中のネットワークを開き、<b>IP 割り当て</b>の横の<b>編集</b>を押して<b>自動 (DHCP)</b>を選び、<b>保存</b>を押します（[Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)）。変更前に元の値をメモしておいてください。
- <b>Mac のプロキシ。</b> <b>システム設定 → ネットワーク</b>で使用中の接続を開き、<b>詳細… → プロキシ</b>で、自分で設定していないプロキシをオフにして<b>OK</b>を押します。
- <b>Mac の DNS。</b> 同じく<b>詳細…</b>から<b>DNS</b>を開き、自分で追加していないサーバーを選んでマイナスボタンを押します（[Apple](https://support.apple.com/guide/mac-help/mh14127/mac)）。

## 使っていたのが Proxy Workbench の場合

- <b>切断</b>を押すと、アプリが変更したインターネット設定が元に戻ります。
- アプリが突然終了した場合は、もう一度起動してください。設定が戻っていないと表示されたら、<b>詳細</b>、<b>設定を元に戻す</b>の順に押します。
- パソコン全体の暗号化 DNS をオンにしていた場合は、<b>以前の設定に戻す</b>を押します。
- すべて削除したい場合は、[アプリを削除する](remove-the-app.ja.md)の手順に従ってください。

このアプリが元に戻せるのは、このアプリ自身が変更した設定だけです。ほかの VPN が残した設定は、上の手順で手動で戻してください。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
