---
layout: guide
lang: ja
title: "iPhone 標準の VPN：できることとできないこと"
description: "Safari で VPN Gate のプロファイルを入れ、手動でサーバーを切り替えたり削除したりする方法と、自分の IKEv2 サーバーを使う場面を説明します。"
entrance: open
order: 14.9
---

# iPhone 標準の VPN：できることとできないこと

[English](iphone-built-in-vpn.md)

アプリを入れられる場合は、まず[サーバーを自動で切り替えるプロファイル](iphone-auto-switch.ja.md)を試してみてください。サーバーが使えなくなると自動で切り替わります。[自分の IKEv2 サーバー](iphone-own-server.ja.md)を使うこともできます。下で説明する VPN Gate の方法なら、アプリも開発者アカウントも不要です。

## 自分の IKEv2 プロファイルを QR コードで送る

1. iPhone とパソコンを同じ自宅のネットワークにつなぎます。Proxy Workbench で **スマートフォンなどの端末 → iPhoneとApple TV → 標準搭載のVPN** を開きます。
2. アプリにすでに IKEv2 サーバーを設定してある場合は、対象の端末を選びます。そうでない場合は、256 KB 以下の既存の XML 形式の `.mobileconfig` ファイルを選びます。プロファイルにはパスワードや証明書が含まれることがあるため、自分のサーバーのファイルだけを使ってください。
3. **QR コードを表示** を押し、コードはほかの人に見せないでください。5 分以内にカメラで読み取り、Safari で開きます。ブラウザーに証明書の警告が出たら、アドレスと SHA-256 フィンガープリントをパソコンの画面と照らし合わせます。違う場合や確認できない場合はキャンセルしてください。リンクは 1 回ダウンロードすると閉じます。
4. ダウンロードを許可し、「設定 → プロファイルがダウンロード済み」を開いて、サーバーのアドレス、証明書、オンデマンドルールを確認します。8 分以内にインストールし、VPN をオンにします。設定後はパソコンの電源を切っても使えます。

リンクを取り消すには **ダウンロードをキャンセル** を押します。インストール済みのプロファイルを削除するには、「設定 → 一般 → VPNとデバイス管理」でプロファイルを選び、「プロファイルを削除」をタップします。

## VPN Gate につなぐ前に

[VPN Gate](https://www.vpngate.net/en/) のサーバーは、見知らぬボランティアが運営しています。開いたサイトのアドレスや暗号化されていない通信は相手に見えます。VPN Gate は[接続ログを少なくとも 3 か月間保存します](https://www.vpngate.net/en/about_abuse.aspx)。また、L2TP/IPsec は古い暗号化方式と公開された共有キーを使います。この接続ではパスワードや銀行の情報を入力しないでください。

この VPN をオンにすると、選んだサーバー経由ですべての通信を送る設定になりますが、接続が切れると VPN を通さずに通信してしまうことがあります。サーバーの自動切り替えや一覧の自動更新には対応していません。

## インストールしてサーバーを選ぶ

1. **Safari** で[アプリもApp Storeも使わない方法](https://proxyworkbench.com/iphone.ja.html#builtin)を開きます。項目を広げて「**前回の確認結果を表示**」をタップし、確認日と国を見ます。プロファイルが利用できない場合は、下の手動設定の手順を見てください。
2. 「**VPNプロファイルをダウンロード**」をタップします。Safari が `iphone-builtin.mobileconfig` を保存した場合は、「ダウンロード」から開きます。**許可**をタップし、[8 分以内](https://support.apple.com/102400)に **設定 → プロファイルがダウンロード済み** を開きます。
3. このプロファイルには署名がありません。「Proxy Workbench · VPN Gate」の中身が VPN 接続だけで、証明書やデバイス管理が含まれていないことを確認してから、**インストール**をタップし、iPhone のパスコードで承認します。
4. **設定 → 一般 → VPNとデバイス管理 → VPN** を開き、「VPN Gate 01」を選んで VPN をオンにします。手動で切り替えるときは、一度オフにしてから別の項目を選び、接続し直します。アルファベットは確認時点の出口の国を表しています。

切断するときは VPN をオフにします。このプロファイルで追加した項目をすべて削除するには、**設定 → 一般 → VPNとデバイス管理** を開き、「Proxy Workbench · VPN Gate」を選んで **プロファイルを削除** をタップします。

## うまくいかないとき

- **プロファイルがない、または日付が古い。** 確認ツールは [VPN Gate の一覧](https://www.vpngate.net/api/iphone/)を使い、学術利用のみのサーバーは飛ばします。出口のアドレス、国、サイトの応答、速度を 1 分おきに 2 回確認し、通過したのが 3 台未満のときは前のプロファイルをそのまま残します。その後サーバーが落ちることもあります。iPhone の一覧を更新するには、新しいプロファイルをダウンロードしてインストールしてください。
- **1 つだけ手動で設定する。** [VPN Gate](https://www.vpngate.net/en/) で L2TP/IPsec に対応した公開サーバーを探し、運営者の利用条件を確認します。VPN の一覧で「VPN構成を追加」をタップし、L2TP を選んでサーバーのアドレスを入力します。[公開されているアカウント名・パスワード・シークレット（共有キー）](https://www.vpngate.net/en/howto_l2tp.aspx)はすべて `vpn` です。すべての通信を送るかどうかを選んで保存します。
- **つながらない。** ネットワークによっては L2TP/IPsec や IKEv2 がブロックされています。別のサーバーや [Wi-Fi プロキシ](iphone-dns-proxy.ja.md)、または [iPhone アプリ](iphone.ja.md)を試してください。VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、WireGuard にはアプリが必要です。暗号化 DNS だけでは VPN になりません。

## iOS が対応している方式

[Apple の資料](https://support.apple.com/guide/platform-support/sup7e57396ba/web)では、L2TP、IPsec、IKEv2 が挙げられています。iOS 17 から 27 の [Apple のプロファイル仕様](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml)では、手動インストールする 1 つのプロファイルに複数の VPN 項目（`com.apple.vpn.managed`）を入れられます。ただし、Linux 上での確認だけでは、お使いの iPhone で必ずつながるとは限りません。

L2TP over IPsec について、[Apple のドキュメント](https://support.apple.com/guide/deployment/depae3d361d0/web)には MS-CHAPv2 のパスワードと共有シークレットを使うと記載されています。暗号化方式は iPhone とサーバーの間で決まり、L2TP のプロファイルでは暗号方式を指定できません。確認ツールは SHA-1 と組み合わせた AES-128 または AES-256 を使います。この L2TP 設定でオンデマンド接続が動くとは Apple は明言していないため、手動で接続してください。

自動接続を使いたい場合は、信頼できるサーバーの対応済み IKEv2 プロファイルを使います。手動で設定する場合は、「VPN構成を追加」から IKEv2 を選び、サーバーのアドレス、リモート ID、アカウントを入力します。現在の iOS では AES と SHA-2 を使ってください。iOS 26 以降、Apple は IKEv2 プロファイル設定から DES、3DES、SHA-1 を削除しています。

うまくいかない場合は、AI に尋ねるか、[Telegram](https://t.me/david1799) または [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) でプロジェクトに連絡してください。
