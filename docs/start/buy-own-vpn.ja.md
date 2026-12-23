---
layout: guide
lang: ja
title: "自分専用の安全なVPN：購入先と選び方"
description: "サーバーの選び方、料金、支払い方法、購入後の操作を紹介します。販売元の価格は確認日とリンク付きです。"
entrance: open
order: 7.5
---

# 自分専用の安全なVPN：購入先と選び方

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> <b>バージョン3.3.3より新しいアプリが必要です。</b> バージョン番号はアプリ画面の下部にあります。[リリース一覧](https://github.com/DavidVoitenko/proxy-workbench/releases)にそれより新しい版がない場合、アプリにはまだこのボタンがありません。
<!-- {% endcomment %} -->

小さなサーバーを借りると、Proxy Workbenchが自分専用のVPNにします。レンタル料は月に約2～7ドルまたはユーロで、アプリは無料です。パソコンのターミナルは不要です。ホスティング会社のサイトにあるサーバーのコンソールへ、用意されたコマンドを1、2個貼り付ける場合があります。

<b>使うボタン：A safe VPN of your own</b>。<b>ツール</b>のページと、<b>ネット → すべての方法と設定</b>にあります。

## 必要ですか

| | 無料サーバー | 自分のサーバー | 既製の有料VPN |
| --- | --- | --- | --- |
| 料金 | 0 | 月に約2～7ドルまたは2～7ユーロ | 販売元を確認 |
| 設定 | ボタン1つ | ホスティング会社に注文し、アプリで3段階 | 通常は販売元のアプリとアカウント |
| 開いたサイトがわかる人 | サーバーの運営者（他人） | ホスティング会社は、サーバーが接続するアドレスを見られます | 会社。記録内容は会社の説明で確認します |
| ほかにアドレスを使う人 | 誰でも | 自分と、キーを渡した人だけ | ほかの利用者 |
| 使える国の数 | 多いが、いつもあるとは限らない | サーバー1台につき1か国 | 通常は多い |
| 起こりうること | サーバーが突然なくなる | アドレスがブロックされ、新しいものが必要になる | サイトに共有アドレスを判別され、拒否される |

まだ迷っていますか。まずは無料の<b>接続</b>を使ってみてください。無料サーバーではパスワード、銀行、仕事を扱わないでください。その場合は自分のサーバーか、信頼できる会社を使います。

自分のサーバーを使っても、身元を隠せるわけではありません。ホスティング会社には誰が支払ったかわかります。ログインしたサイトには自分が誰かわかります。アドレスはいつも同じで自分専用なので、サイトにそれを覚えられることもあります。

## 購入するもの

VPS、または「仮想サーバー」と呼ばれるものです。注文時に次を選びます。

- <b>メモリ：</b> 1 GBあれば十分で、512 MBでも使えます。それ以上に払う必要はありません。
- <b>システム：</b> UbuntuかDebianだけを入れたものを選びます。WordPress、LEMP、Pleskなどのソフトが入ったイメージは避けてください。ウェブサーバーがVPNに必要なポートを使っているためです。Amazon Lightsailでは<b>OS Only</b>のタブを選びます。
- <b>アドレス：</b> 専用のIPv4が必要です。最安プランにはIPv6しかないことがあり、その場合は使えません。
- <b>通信量：</b> 1人なら月500 GBで通常は十分です。高画質動画は1時間に数GB使います。受信と送信を合算する販売元では、1 TBの半分しか使えない場合があります。上限を超えたときの扱いも確認してください。速度を落とす会社もあれば、追加料金を取る会社もあります。Amazon Lightsailでは超過分1 GBにつき0.09ドルからかかり、100 GBではサーバー本体より高くなります。
- <b>契約期間：</b> 1時間ごとか1か月。最初から1年分を払わないでください。
- <b>SSHキー：</b> アプリに表示された行を貼り付けます。<b>Create a key for the server</b>ボタンで作成できます。

管理パネル、バックアップ、ライセンス、2つ目のアドレスは不要です。

## 国の選び方

- <b>近いほど速い。</b> 通常は別の大陸より近隣の国が適しています。
- <b>使いたいサイトが開く国を選ぶ。</b> AIや動画サービスはどの国でも使えるわけではありません。
- <b>自分の国を隠したいですか。</b> 別の国のサーバーを選びます。
- <b>法律は国によって異なります。</b> 住んでいる場所とサーバーの設置場所で許可されていることを確認してください。サーバー経由の利用については自分が責任を負います。

データセンターのアドレスは、自分専用のサーバーでもサイトや銀行に拒否されることがあります。まず1時間または1か月だけ借りて、使いたいサイトが開くか確認してください。

## 支払い方法と求められる情報

- 多くの販売元はカードとPayPalに対応しています。暗号資産に対応していないところもあります。
- 銀行カードが海外で拒否される場合があります。情報を入力する前に確認してください。販売元のサイトに支払い方法が載っています。
- バーチャルカードやプリペイドカードは、使えない場合があります。
- 新規利用者は、電話番号の確認や書類の提示を求められることがあります。正しい情報を入力してください。他人の情報や架空の情報で注文すると、取り消される場合があります。
- 注文中はVPNとプロキシを切ってください。販売元から求められることがあります。

## 安く試す方法

1. 時間単位の支払いを選びます。夕方だけ使うなら数セントです。
2. 設定して、使いたいサイトを開きます。
3. 合わない場合は、ホスティング会社のサイトでサーバーの<b>削除</b>を押します。停止しただけでは料金がかかります。

時間単位で払えない場合は、返金の条件を読み、まず1か月分だけにします。

## サーバー販売元

<b>この一覧から当プロジェクトに収入はなく、特定の販売元を推奨するものではありません。</b> リンクは通常のリンクで、当プロジェクトに報酬は入りません。販売元はアルファベット順です。

確認日に次の条件を満たした、よく知られた販売元を掲載しています。

- 価格が販売元自身のページにあり、アカウントなしで確認できる。
- 税抜き月7ドルまたは7ユーロ以下で、メモリ512 MB以上、UbuntuまたはDebian、専用IPv4が付くプランがある。
- 1年契約を条件にしない、1か月分の料金である。
- サイトに支払い方法が記載されている。

一覧にないからといって、悪い販売元とは限りません。サイトを確認しましたが、ここに載せた販売元から購入はしていません。

<!-- sellers: day -->

2026年12月23日に販売元のサイトで価格と規約を確認しました。その後、変更されている場合があります。支払う前に販売元のページを確認してください。

<!-- /sellers: day -->

<!-- sellers: servers -->

| 販売元 | 条件に合う最小プラン | 設置場所 | 支払い方法 | 求められるもの | 試用方法 |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu)、米国 [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB：メモリ1 GB、通信量1 TB。月 <b>$5</b>、1時間 $0.0075 | 米国、カナダ、欧州7か国、インド、インドネシア、日本、シンガポール、オーストラリア、ブラジル | カード、PayPal、Google Pay | SMSでコードを受け取れる電話番号 | 時間単位。残額は申請すれば返金。最初の7日以内にアカウントを閉じれば全額、その後は5ドルを差し引き |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/)、米国 [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux、512 MB：メモリ512 MB、送受信合算の通信量1 TB。月 <b>$5</b>、1時間 $0.0067。3.50ドルのプランにはIPv4がなく対象外 | 米国、カナダ、欧州6か国、アジアとオーストラリアの8地域、ブラジル | 主なクレジットカード | コードを受け取る電話番号、住所、支払い方法 | 時間単位。新規利用者には最大200ドル分のクレジットを提供 |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/)、ドイツ [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4：メモリ8 GB、通信量の固定上限なし（公正利用）。月 <b>€6.40</b>。1か月払いは初回に2ユーロ追加。税額は国による | 欧州、アメリカ、アジア、オーストラリア | カード、PayPal。ユーロでは銀行振込とSkrillも可。暗号資産不可 | 確認したページには記載なし | 個人は14日以内なら解約可能 |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets)、米国 [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB：メモリ512 MB、通信量500 GB。月 <b>$4</b>、1時間 $0.00595 | 米国、カナダ、オランダ、ドイツ、英国、インド、シンガポール、オーストラリア | カード、PayPal、Google Pay、Apple Pay、Alipay。ステーブルコインは一部のみ。バーチャル・プリペイドカード不可 | 支払い方法。PayPalは5ドルの確認支払い | 秒単位。返金なし |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/)、ドイツ [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02：メモリ1 GB、通信量20 TB、シンガポールでは500 GB。<b>€5.49</b>／月、€0.0088／時間。フィンランドのIPv4付き価格、税別。ドイツ€6.49、シンガポール€7.99。Cost-Optimizedシリーズは確認日に「利用不可」と表示 | ドイツ、フィンランド、シンガポール。米国はより高額 | カード、PayPal、SEPA口座振替、銀行振込。Apple Payと暗号資産は不可 | パスポートまたは身分証、本人名義カードによる前払いを求める場合があります。VPNなしで登録するよう求められます | 時間単位 |
| [IONOS](https://www.ionos.com/servers/vps-usa)、ドイツ [2](https://www.ionos.com/servers/vps) | VPS S+：メモリ2 GB、通信量無制限。月 <b>$6</b>。米国向けサイトの価格で、税が加算される場合あり | 米国、英国、ドイツ、スペイン | Visa、Mastercard、American Express、Discover、PayPal（米国向けサイト） | 確認したページには記載なし | 30日間返金保証。いつでも解約可 |
| [Kamatera](https://www.kamatera.com/pricing/)、米国・イスラエル [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB：メモリ1 GB、通信量5 TB。月 <b>$4</b> | 米国、カナダ、欧州7か国、イスラエル、香港、日本、シンガポール、オーストラリア | 名義入りカード。カードで初回支払い後はPayPalも可 | 銀行の本人確認（3-D Secure）に対応したカード。ない場合は10ドルの預け金 | サーバー1台、通信量1 TBまで30日無料。カードが必要。期限前に削除しないと自動で課金開始。利用中の月は返金なし |
| [LunaNode](https://www.lunanode.com/pricing)、カナダ [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s：メモリ1 GB、通信量1 TB。月 <b>$3.50</b>、1時間 $0.00486 | カナダ（トロント） | カード、PayPal、Bitcoin | VPNやプロキシを切って登録するよう求められます。自分専用VPNは許可されますが、公開VPNは不可 | 時間単位、前払い。残額は申請により返金 |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/)、フランス [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1：メモリ4 GB、通信量無制限、アジアは500 GB。<b>€4.49</b>／月。アイルランド向けの月払い価格、税別。ページの3.81ユーロは12か月契約の価格（リンク6は公開価格表）。確認日には在庫切れ | 欧州、米国、インド、シンガポール、オーストラリア | カード、PayPal | 注文を手動で確認し、書類を求める場合があります | 個人は14日以内なら解約可能。利用済みの日数分は差し引き |
| [Vultr](https://www.vultr.com/pricing/)、米国 [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB：メモリ1 GB、通信量1 TB。月 <b>$5</b>、1時間 $0.007。IPv4付き512 MBは3.50ドル（ニューヨーク近郊のみ）。2.50ドルのプランにはIPv4なし。価格ページが開かなかったため、リンク2の公開プラン一覧を参照 | 6大陸の31都市 | カード、PayPal、Alipay、UnionPay、BitPay経由の暗号資産 | メールアドレスと支払い方法 | 時間単位。返金なし |
| [Webdock](https://webdock.io/en/pricing)、デンマーク [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential：メモリ2 GB、送信通信量1 TB。月 <b>€2.15</b> | デンマーク | カード、PayPal | 確認したページには記載なし | 最短契約は1か月。返金なし |

<!-- /sellers: servers -->

販売元名の横の番号は、確認に使った別ページへのリンクです。

<b>ユーザー名。</b> アプリで入力します。販売元のサイトでは次のように案内されています。

<!-- sellers: logins -->

- Amazon Lightsail：`ubuntu`または`admin`（Debian）
- Contabo：`root`
- DigitalOcean：`root`
- Hetzner：`root`。サイトのコンソールでパスワードを求められたら、<b>Rescue → Reset Root Password</b>で発行します。
- LunaNode：`ubuntu`または`debian`
- OVHcloud：`ubuntu`または`debian`
- Vultr：`root`
- Webdock：空のサーバーでは管理画面でユーザーを作成します（<b>Shell Users</b>）。キーを登録し、<b>Passwordless Sudo</b>をオンにします。`admin`はウェブサーバー入りのイメージ専用で、この用途には合いません。

<!-- /sellers: logins -->

ほかの販売元ではサーバーについて届いたメールを確認してください。通常は`root`です。

## 避けたほうがよい販売元

- 一覧のどの販売元よりも大幅に安い、または「一度払えば永久利用」とうたっている。
- 会社名、住所、返金規約がサイトにない。
- 暗号資産か個人への送金しか受け付けない。
- 「完全匿名」「何でも許可」「ブロックされない」と約束する。
- 空のサーバーではなく、キーや「設定済みVPNサーバー」を販売する。販売元が引き続きアクセスできるためです。
- メールのパスワードやキーのファイルを求める。本物のホスティング会社が必要とするのは、`ssh-ed25519`で始まる行だけです。

## 購入後にする3つのこと

1. <b>購入する。</b> アプリで<b>すべての方法と設定 → A safe VPN of your own</b>を開き、<b>Create a key for the server</b>を押します。表示された行を注文画面の「SSH key」欄にコピーします。すでにサーバーがある場合や欄がない場合は、コマンドをコピーしてホスティング会社サイトのサーバーコンソールに貼り付けます。
2. <b>アドレスを貼り付ける。</b> `203.0.113.5`のような形式です。ホスティング管理画面か案内メールにあります。ユーザー名も確認してください。
3. <b>Set up.</b> アプリにサーバー上で変更する内容とサーバーの指紋が表示されます。指紋をホスティング会社のサイトにあるものと比べてください。表示されない場合は、横にあるコマンドをサーバーコンソールで実行すると確認できます。同じなら<b>サーバーを設定</b>、続いて<b>接続</b>を押します。

スマホで使うには、設定後に<b>Show the code to a phone</b>を押し、カメラをコードに向けます。詳しくは[Android](phone-android.ja.md)と[iPhone](phone-iphone.ja.md)を参照してください。

## うまくいかないとき

- <b>「The server did not let the app in. Check the user: some sellers use ubuntu, debian or admin instead of root. And check that the key from the app is on the server」</b> ユーザー名とキーを確認します。<b>Create a key for the server</b>をもう一度押しても、同じキーが表示されます。コマンドをサーバーのコンソールに貼り付けます。アプリのユーザー名は、コンソールへのログインに使ったものと同じにしてください。
- <b>コンソールでパスワードを求められる。</b> ホスティング管理画面か案内メールを確認してください。多くの場合、そこで再設定できます。コンソールに文章を貼り付けられない場合は、コマンドを入力します。
- <b>「The server is set up, but it does not answer from here. Open these ports in the firewall of the hosting panel, then press “Connect”: {ports}」</b> ホスティング会社側にもファイアウォールがあります。アプリが示したポートをそこで開きます。Amazon LightsailではUbuntuとDebianの初期設定で22と80だけが開いています。
- <b>「このサーバーは使えません。Debian か Ubuntu の普通の仮想サーバーを使ってください。」</b> または <b>「Another program on the server already holds a port the VPN needs, most often a web server. Install plain Ubuntu or Debian on the server again in the hosting panel (this erases it), then set it up once more」</b>。ホスティング管理画面でUbuntuかDebianだけを入れ直します。サーバー上のデータはすべて消えます。
- <b>使いたいサイトが拒否する。</b> 別の国か販売元を試してください。AIサービスには[専用の確認方法](ai-services.ja.md)があります。
- <b>もう使わない。</b> 支払いが続かないよう、ホスティング会社のサイトでサーバーを削除します。

ほかの質問は[自分のサーバーを設定する](own-server.ja.md)を参照してください。

## 安全に使うために

- <b>月に1回、システムを更新します。</b> アプリは更新しません。サーバーのコンソールで`sudo -i`、続けて`apt update && apt upgrade`を入力し、ホスティング管理画面からサーバーを再起動します。
- <b>ホスティング会社のアカウントを守ります。</b> アカウントに入られると、サーバーも使われます。他で使っていないパスワードを設定し、2段階認証を有効にしてください。
- <b>キーのファイルやサーバーのパスワードを人に渡さないでください。</b> 友人にはアプリのコードかリンクを渡せば十分です。友人がサーバー経由で何をしたかについても、自分に確認が求められます。

## VPNではなくプロキシが必要な場合

プロキシは1つのアプリまたはブラウザープロファイルのアドレスを変えます。パソコンの通信すべてを暗号化するものではありません。プロキシ経由で開いたサイトは販売元にわかります。ユーザー名とパスワード付きのプロキシを購入してください。認証がなければ、アドレスを知った人なら誰でも使えます。

| 種類 | 内容 | 用途 | 適正価格 |
| --- | --- | --- | --- |
| データセンター | サーバーのアドレス | 価格確認、スクリプト、保護が厳しくないサイトに高速・低価格 | 専用アドレスは月約$0.5～2.5、共有100個で約$3 |
| 家庭用（住宅） | 家庭のインターネット接続のアドレス | データセンターを拒否するサイト | 1 GBあたり約$1～8 |
| モバイル | 携帯電話網のアドレス | 特に厳しいサイト向け。他の用途では割高なことが多い | 1 GBあたり$2から、または1日約$10 |

共有プロキシは安価ですが、他の利用者が原因でサイトにブロックされていることがあります。家庭用はGB単位なので、動画を見ると高くつきます。家庭用アドレスがどこから来るか、所有者が利用を許可したかを販売元に確認してください。

### プロキシ販売元

選び方は同じです。自社サイトでアカウントなしに価格を確認でき、電話や契約なしで少量を注文でき、支払い方法が掲載されていること。企業専用とサイトに書かれた販売元は載せていません。<b>この一覧から当プロジェクトに収入はなく、特定の販売元を推奨するものではありません。</b>

<!-- sellers: proxies -->

| 販売元 | データセンター | 家庭用 | モバイル | 支払い方法 | 求められるもの | 試用方法 |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 1 GB $0.50 | 1 GB $1 | 1 GB $2 | カード、Google Pay、Apple Pay、Alipay。本人確認後は暗号資産も可 | 暗号資産払いでは書類 | 初回注文$5、2回目以降$50から。初回は7日以内の返金を約束。暗号資産は返金なし |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 共有100個で月$3.50 | 1 GB $4 | 1 GB $8（確認日の割引で$4） | カード、PayPal、Google Pay、Apple Pay、Alipay、暗号資産（一部の種類を除く） | 確認したページには記載なし | 3日間・100 MB無料。その後は自動でプラン開始。使用量20%以下なら14日以内返金 |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 専用5個、30日で$9 | 1 GB $7.35 | 1アドレスで1日$10.11、30日$130 | カード、PayPal、Google Pay、Apple Pay、Alipay、暗号資産 | PayPalでは本人確認 | 家庭用は動作しない場合、利用100 MB以下なら24時間以内に返金。暗号資産は返金なし |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 1アドレス月$1 | 1 GB $5 | 1 GB $7.50 | カード、PayPal、Google Pay、Apple Pay。暗号資産不可 | 全員が会社名、連絡先、利用目的を記入。販売元によれば少なくとも4分の1を拒否 | 最小プラン月$15、返金なし。無料試用は申請制 |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | 1アドレス$0.49から。期間は注文時に選択 | 1 GB $3.50 | 1アドレス$10から。期間は注文時に選択 | カード、PayPal、暗号資産 | 確認したページには記載なし | 動作しない場合、24時間以内なら返金または交換 |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 米国のアドレス1個につき月$2.50、5個から | 1 GB $3.50 | 月$250から | カード、PayPal。暗号資産不可 | 確認したページには記載なし | カードなしで無料試用。データセンターは2日以内返金 |
| [Webshare](https://www.webshare.io/pricing) | 共有100個で月$2.99 | 1 GB $3.50 | 取り扱いなし | カード。スマホではGoogle Pay、Apple Payも可 | 確認したページには記載なし | 共有10個と月1 GBがカードなしで無料。通信量が少なければ2日以内返金 |

<!-- /sellers: proxies -->

推測で埋めていません。「確認したページには記載なし」は、確認したページに価格や条件がなかったという意味です。税が加算される場合があります。

### 大量注文の前に確認する

1. 最小単位で購入します。アドレス1つ、1 GBまたは1日分です。
2. パソコンでは<b>自分のプロキシを使う</b>を押し、Androidでは<b>その他 → 自分のサーバーまたはプロキシ</b>を開きます。販売元からの行を貼り付けて<b>確認して接続</b>を押します。
3. [速度とアドレスの安全性](../vpn/speed-and-cleanliness.md)を開き、国、速度、アドレスが載っているリストを確認します。
4. 使いたいサイトを開きます。1、2日使えたら追加購入します。

使えない場合はすぐに販売元へ連絡してください。返金を受けられる期間が1、2日しかないことがあります。

うまくいきませんでしたか。AI に尋ねるか、[プロジェクトに連絡](https://github.com/DavidVoitenko/proxy-workbench/discussions)してください。
