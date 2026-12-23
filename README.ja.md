<!-- Generated. Edit packaging/readme/ja.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="開いた庭の門から光る地球へ続く道。大きな丸い電源ボタンのあるノートパソコンとスマートフォン" width="100%"></picture>

# Proxy Workbench

**無料 VPN と無料プロキシをひとつのアプリで。ボタンひとつで使えます。アカウントも不要です。**

**接続**を押すと、ブロックされたサイトを開ける方法を探し、自動で接続します。

<a href="#download"><img src="docs/assets/readme/download.ja.svg" alt="ダウンロード" height="56"></a>

Windows · macOS · Linux · Android · App Store のアプリを使う iPhone

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=%E3%83%90%E3%83%BC%E3%82%B8%E3%83%A7%E3%83%B3&amp;color=0f9d6b" alt="バージョン" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89%E6%95%B0&amp;color=0f9d6b" alt="ダウンロード数" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=%E3%83%A9%E3%82%A4%E3%82%BB%E3%83%B3%E3%82%B9&amp;message=MIT&amp;color=0f9d6b" alt="ライセンス" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <b>日本語</b> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## 4.0.0 をダウンロード

お使いの行のいちばん上にあるファイルを選んでください。Windows と Mac では、ほかに何もインストールする必要はありません。 初めて接続するとき、アプリが GitHub から追加の部品を自動でダウンロードします（約 20 MB）。

<details>
<summary>Windows や macOS にファイルを止められましたか？確認して開く方法</summary>

Mac と Windows 用の 4.0.0 には発行元の署名がないため、システムに警告が表示されます。 まず、ファイルが置き換えられていないか確認します。64 文字の指紋である SHA-256 が、[SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) の該当行と一致する必要があります。 チェックサムが見つからないとき、または違うときは、**ファイルを開かないでください**。 チェックサムが一致しても、発行元が確認されたことにはなりません。

`FILE` をファイル名に置き換えてください：

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[システムの警告に対処してファイルを開く手順](docs/download-warnings.md#if-your-system-warns-about-a-download). お使いの Mac の種類は？Apple メニューの **この Mac について**にチップまたはプロセッサ名が表示されます。 更新する前に、[データのコピーを保存](docs/storage.md#move-to-another-computer)してください。アプリを終了し、データフォルダー全体を手動でコピーします。内蔵のコピー機能では、VPN のリンク、自分のサーバー、保存したプロキシはコピーされません。

</details>

| システム | ダウンロード |
| --- | --- |
| **Windows**（x64、ほとんどのパソコン） | [インストーラー](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [インストール不要の ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**、Apple チップ（M1 以降） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**、Intel プロセッサ | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 以降（ARM64、ほとんどのスマートフォン） | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [アプリを使わない 3 つの接続方法](docs/start/phone-iphone.ja.md) |
| Python 3.11 以降が使えるシステム | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [セットアップ](docs/manual.en.md#install) |

[すべてのダウンロード](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [ソースコード](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

GitHub が開けない人には、[インターネットなしでアプリを渡せます](docs/start/without-internet.ja.md)。

<p align="center"><a href="docs/start/connect.ja.md"><img src="docs/assets/screenshots/open/connected.webp" alt="「ネット」の画面。接続中で、国名と大きな丸いボタンが表示されています" width="76%"></a> <a href="docs/start/phone-android.ja.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="スマートフォンの Workbench VPN：接続中、国、速度" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### ブロックされたサイトを開く

パソコンやスマートフォンで使える無料 VPN です。

**1.** アプリを開き、**ネット**を選びます。

**2.** **接続**を押します。初回は、無料の他人のサーバーを使ってよいか、アプリが一度だけ確認します。

**3.** **接続しました**または**オン（サーバーなし）**と表示されたら、サイトを開きます。

**[接続方法を順番に見る →](docs/start/connect.ja.md)**

</td>

<td width="50%" valign="top">

### 使えるプロキシを見つける

テストやスクリプト、プログラムで使う無料アドレスです。

**1.** **チェック**を選び、確認してよいサイトを入力します。空欄のままでもかまいません。

**2.** **検索**を押します。そのサイトを実際に開けたプロキシだけが残ります。

**3.** **コピー**を押すか、プロキシを自動で切り替えるアドレスをプログラムに渡します。

**[プロキシの探し方を順番に見る →](docs/start/find-free-proxies.ja.md)**

</td>

</tr>
</table>

## 無料で使うか、自分のプロキシやサーバーを使うか

どの場合もアプリは無料です。まずはボタンひとつから始めましょう。いつも同じアドレスを使いたい場合は、購入したプロキシを使えます。VPN を購入済みなら、その VPN のアプリをお使いください。

|  | 無料の他人のサーバー | 自分のプロキシ | 自分のサーバー（上級者向け） |
| --- | --- | --- | --- |
| **料金** | 無料 | サービス提供者が決めた料金 | ホスティング会社に払う小さなサーバーの利用料 |
| **速度** | その都度変わります。アプリが見つけた中で速いものを使います | 比較的安定しています。提供者によって異なります | 安定しています。他の人と共有しません |
| **開いたサイトを見られる人** | サーバーの運営者。無料プロキシを使う場合やサーバーを使わない場合は、インターネットプロバイダーにも見えます | 販売元とインターネットプロバイダー | ホスティング会社はアクセス先を見られ、支払った人もわかります |
| **向いている用途** | サイト、ニュース、動画。パスワード入力や銀行の利用には向きません | 普段使い、固定アドレス、使う国を選びたいとき | 普段使い、メールや仕事、家族との共有 |
| **始め方** | [ボタンをひとつ押す](docs/start/connect.ja.md) | [販売元から届いた情報を貼り付ける](docs/start/own-proxy.ja.md) | [アプリに設定してもらう](docs/start/own-server.ja.md) |

## できること

| できること | パソコンで | Android スマートフォンで |
| --- | --- | --- |
| ボタンひとつでブロックされたサイトを開く | ✓ | ✓ |
| 国を選ぶ | ✓ | ✓ |
| 自分のプロキシ経由で接続する | ✓ | ✓ |
| 銀行は VPN の対象外にする | ✓ | ✓ |
| サイトが開かない理由を調べる | ✓ | ✓ |
| AI サービスが受け付ける接続方法を探す | ✓ |  |
| サーバーなしで Telegram を使えるようにする | ✓ |  |
| 許可されたサイトだけ開けるネットワークに備えて、サーバーを保存する | ✓ | ✓ |
| 無料プロキシを探し、自分のサイトでチェックする | ✓ |  |
| プログラム用のひとつのアドレス。その先ではプロキシが切り替わります | ✓ |  |
| インターネットなしでアプリを渡す | ✓ | ✓ |
| 再起動後にもう一度接続する | ✓ | ✓ |
| 自動で更新する | ✓ | ✓ |
| API、MCP、n8n、Docker | ✓ |  |

アプリが役に立ちましたか？このページの上にある星を付けてください。ほかの人にも見つけてもらいやすくなります。

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### パソコンの VPN

- **[ボタンひとつ](docs/start/connect.ja.md)。** アプリが使える方法を探します。サーバーを使わない方法、無料サーバー、チェック済みの無料プロキシを試します。
- **[国](docs/start/connect.ja.md)。** いちばん速い国か、一覧から選べます。
- **[自分のプロキシ](docs/start/own-proxy.ja.md)。** 販売元から届いた情報を貼り付け、**確認して接続**を押します。
- **[サーバーが使えなくなったら](docs/start/connect.ja.md)、** 次に使えるサーバーへ切り替えます。無料サーバーを許可していれば、そのひとつに切り替わることもあります。
- **[パソコン全体かブラウザーか](docs/start/whole-computer.ja.md)。** スイッチを入れるとすべてのプログラムが VPN を使います。オフならブラウザーと大半のプログラムが対象です。
- **[接続するサイト](docs/start/whole-computer.ja.md)。** すべて、一覧にあるサイトだけ、または銀行など一覧にあるサイト以外のすべてを選べます。
- **[必ず開きたいサイト](docs/start/connect.ja.md)。** 最大 8 つ指定すると、そのすべてを開ける方法でのみ接続します。
- **[アドレスを常に隠す](docs/start/connect.ja.md)。** サーバーを使わない方法はスキップします。**パソコン全体**がオフの場合、ブラウザー内の通話や一部のプログラムは VPN を通らないことがあります。
- **[接続が切れたら通信を止める](docs/start/whole-computer.ja.md)。** 初期設定ではオフです。ブラウザーのサイトは VPN 経由になるまで待ちます。すべてのプログラムで有効にするには、**パソコン全体**もオンにしてください。
- **[再起動後に再接続](docs/start/connect.ja.md)**するには、**パソコン起動時に自動接続**にチェックを入れます。**パソコン全体**がオンの場合は、毎回システムの許可が必要なため、**接続**を押してください。
- **[時計の横のメニュー](docs/start/connect.ja.md)**は Mac で使えます。Windows では、まず**詳細モード**をオンにし、**使い方 → バックグラウンド層 → システムトレイアイコンを表示**を選んで、**適用**を押します。
- **[サーバーを使わずサイトを開く](docs/start/site-does-not-open.ja.md)。** サイト名を分けて送るため、一部のブロックを通り抜けられることがあります。
- **[Telegram](docs/start/telegram.ja.md)。** サーバーもアカウント登録も使わずに、メッセージを受け取れます。
- **[暗号化 DNS](docs/manual.en.md#open)。** アプリは保護された通信でサイトのアドレスを問い合わせます。返事がなければ、これまでどおりネットワークに問い合わせます。
- **[別のアドレス](docs/manual.en.md#open)。** 別のサーバーを使うか、自分のモデム、モバイルプロキシ、クラウドサーバー用の新しいアドレスを取得できます。
- **[サイトが開かない理由](docs/start/site-does-not-open.ja.md)。** アドレスを入力すると、原因をわかりやすく表示し、役立つ可能性のあるボタンを案内します。

### Android

- **[スマートフォンでも同じボタン](docs/start/phone-android.ja.md)。** パソコンもアカウントも使わず、専用アプリで接続できます。
- **[国](docs/start/phone-android.ja.md)。** いちばん速い国か、好きな国を選べます。
- **[VPN を使うアプリ](docs/start/phone-android.ja.md)。** 銀行アプリなどを VPN の対象外にできます。
- **[自分のプロキシ](docs/start/phone-android.ja.md)。** 販売元から届いた情報を貼り付けるか、コードを読み取ります。
- **[サイトが開かないとき](docs/start/phone-android.ja.md)** は、スマートフォンが理由を調べます。
- **[身近な人に渡す](docs/start/without-internet.ja.md)。** インターネットがなくても、スマートフォンからスマートフォンへアプリを渡せます。

Android アプリは Android 10 と 14 のエミュレーターでテストし、実機 1 台で接続しました。実際にブロックがあるネットワークではまだ試していません。

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="スマートフォンの Workbench VPN：接続中、国、速度" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN の国の画面：国ごとの応答速度を棒グラフで表示" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN の自分のプロキシ画面：「確認して接続」ボタン" width="30%"></p>

### iPhone、3 つの接続方法

- **[自分のものを使わない](docs/start/phone-iphone.ja.md)。** パソコンが無料サーバーを探し、自動で更新される一覧をスマートフォンに渡します。
- **[アプリを使わない](docs/start/phone-iphone.ja.md)。** iPhone を同じ Wi-Fi のパソコンにつないでインターネットを使います。
- **[自分のプロキシを使う](docs/start/phone-iphone.ja.md)。** パソコンでコードを読み取れば、その後はパソコンなしで使えます。

これらの方法は、実機の iPhone ではまだ試されていません。

### AI サービス

- **[実際にチェック](docs/start/ai-services.ja.md)。** ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney、Mistral が、お使いのアドレスや国から使えるか調べます。
- **[使える方法を探して接続](docs/start/ai-services.ja.md)。** 必要なサービスを選ぶと、すべてで使えるアドレスをアプリが探します。

### 許可されたサイトだけ開けるネットワーク

- **[確認する](docs/start/allowed-sites-only.ja.md)。** 該当するネットワークか確認できます。現在、アプリが把握している許可サイトは1か国分のみです。手動での確認方法はガイドをご覧ください。
- **[備えておく](docs/start/allowed-sites-only.ja.md)。** ネットワークがまだ開いているうちに、ダウンロードできなくなったとき用の稼働中サーバーを最大 200 個保存します。

このようなネットワークから抜け出す方法は保証できません。通信事業者や地域によって異なり、日ごとに変わります。

### ほかの人のために

- **[インターネットなしでアプリを渡す](docs/start/without-internet.ja.md)。** USB メモリ、Wi-Fi、画面のコードを使えます。
- **[パスワードで保護](docs/start/without-internet.ja.md)。** 使えるサーバーを保護されたファイルひとつにまとめて渡せます。
- **[スマートフォンを接続](docs/start/phone-iphone.ja.md)**するには QR コードを使います。

### プロキシ

- **[無料リスト](docs/start/find-free-proxies.ja.md)。** 公開リスト 112 件が最初から有効です。自分のリストも追加できます。
- **[さまざまな形式のプロキシ](docs/start/own-proxy.ja.md)。** 1 行のアドレス、表、提供者からのメッセージ、リンクを貼り付けられます。
- **[無料プロキシ経由で VPN に接続](docs/start/free-proxies-vpn.ja.md)。** 指定したサイトをプロキシ経由で開けるときだけ接続します。
- **[指定したサイトでチェック](docs/start/check-my-list.ja.md)。** 実際にリクエストを送り、好きな回数だけチェックして、期待した応答か確認します。
- **[国、速度、応答時間](docs/speed-test.md)**をプロキシごとに表示します。
- **[自分のアドレスが伝わるか](docs/manual.en.md#check)。** プロキシ経由でアクセスしたとき、サイトに自分のアドレスが伝わるか確認できます。
- **[偽の証明書](docs/start/free-proxies-vpn.ja.md)。** チェックしたサイトの証明書を差し替えたことが検出されたプロキシは除外します。
- **[失敗の理由](docs/manual.en.md#check)。** 応答なし、パスワード違い、サイト側の拒否などを説明します。
- **[履歴](docs/manual.en.md#check)。** 前のチェック結果が残るので、長く使えるプロキシがわかります。
- **[スケジュール](docs/schedule-cli.md)。** 自宅のサーバーでも、設定した時刻に再チェックできます。
- **[有料アカウント](docs/provider-adapters.md)。** 提供者からリストを読み込み、自分のサイトで提供者を比べられます。
- **[家庭用ルーターでも使いやすく](docs/start/find-free-proxies.ja.md)。** ルーターが新しい接続を受け付けない場合、検索を遅くして再試行します。

<a href="docs/start/find-free-proxies.ja.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="アプリが使えるプロキシを見つけ、「コピー」ボタンが表示されています" width="100%"></a>

### プログラム用のひとつのアドレス

- **[ひとつのアドレス](docs/start/one-address.ja.md)、** `127.0.0.1:8899` はログイン名とパスワードを設定して使います。HTTP と SOCKS5 を受け付け、接続ごとに使えるプロキシへつなぎます。
- **[自動で切り替え](docs/exit-rotation.md)**は、オンにすると接続失敗時や数分ごとに切り替わります。https:// のサイトで拒否された場合は、**今すぐ切り替える**を押すか、スクリプトから切り替えを指示できます。
- **[自分のプロキシや有料プロキシ](docs/exit-rotation.md)**も使えます。有料のものには 1 日の上限を設定できます。
- **[モバイルプロキシ](docs/exit-rotation.md)。** アプリが提供者のリンクを開き、新しいアドレスを待ちます。
- **[同じアドレスを保つ](docs/manual.en.md#gateway)。** ログイン名にセッション名を設定すると、指定した時間は同じプロキシを使います。
- **[グループ](docs/group-ports.md)。** 国ごと、用途ごとにポートを分けられます。
- **[自宅のネットワーク](docs/manual.en.md#gateway)。** パスワードを設定すれば、ほかの端末からもこのアドレスを使えます。

### 書き出し

- **[ファイル](docs/manual.en.md#export)。** TXT、CSV、JSON、proxychains 用リスト、PAC ファイル、自分の形式に対応しています。
- **[アンチ検出ブラウザー](docs/antidetect.md)。** AdsPower、Dolphin Anty、GoLogin、Multilogin、Octo Browser、Undetectable、Incogniton、MoreLogin、Kameleo に対応しています。
- **[Clash と sing-box](docs/manual.en.md#export)。** これらのクライアント用に設定済みのプロファイルを作れます。
- **[自分の IPv6 範囲](docs/ipv6-prefix.md)。** 借りたサーバーひとつを、接続ごとに新しいアドレスを使うプロキシにできます。

### 自動化

- **[API](docs/api.md)。** ローカル HTTP 経由でチェックを開始し、結果を取得できます。
- **[MCP](docs/mcp-status.md)。** AI エージェント向けのローカルサーバーです。許可するまでは読み取り専用です。
- **[n8n](docs/n8n.md)。** コミュニティノード `n8n-nodes-proxy-workbench` を使えます。
- **[Docker](docs/docker.md)。** サーバーや NAS でチェック、API、ゲートウェイを動かせます。
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- Chrome と Firefox 用の**[ブラウザー拡張機能](docs/browser-extension.md)**もあります。[Home Assistant](docs/home-assistant.md)、[Grafana](docs/group-metrics.md)、[Crawlee](docs/crawlee.md)用のファイルも用意しています。
- **[コマンドライン](docs/guide.md)。** ほとんどの機能を端末からも使えます。Python パッケージでは `proxy-workbench --help`、Windows インストーラー版では `proxy-workbench-cli --help` を実行します。

### 使いやすさとプライバシー

- **12 言語**に対応。ダークテーマとライトテーマを選べます。
- **[アプリは自動で更新](docs/auto-update.md)**し、ファイルも事前に確認します。Mac では最後の操作が必要で、Android では確認を求められることがあります。この機能はオフにもできます。
- **アカウント不要**。利用状況の統計も集めません。
- **[リンクと結果はパソコンに保存](docs/privacy.md)**され、設定と同じフォルダーにまとまっています。
- **[別のパソコンへ移す](docs/start/new-computer.ja.md)。** アプリを終了し、データフォルダー全体を手動でコピーします。内蔵のコピー機能では、VPN のリンク、自分のサーバー、保存したプロキシはコピーされません。

### 上級者向け

- **[自分のサーバーに接続](docs/start/i-have-a-key.ja.md)。** VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、AnyTLS、WireGuard、AmneziaWG のリンクやサブスクリプションに対応しています。
- **[新しいサーバーをまとめて設定](docs/start/own-server.ja.md)。** Debian または Ubuntu のサーバーを借りてください。アプリが変更内容を表示してから設定します。
- **[インターネットを共有](docs/start/help-relatives.ja.md)。** 身近な人があなたのパソコン経由で接続できます。1 日あたりの上限は自分で決められます。
- **[自分の入口サーバー](docs/start/own-entry-server.ja.md)。** 7 つの手順で設定します。追加料金を払う前にアドレスをチェックできます。
- **[Tor](docs/start/connect.ja.md)。** パソコンに Tor Browser が必要です。Tor をブロックするネットワーク向けのブリッジも使えます。
- **[Cloudflare WARP](docs/start/connect.ja.md)。** Cloudflare の規約に同意すると、アプリが無料のリンクを取得します。
- **[Psiphon](docs/manual.en.md#open)。** ご自身で用意した Psiphon のコンソール版と設定ファイルに対応しています。
- **[ほかの方法がすべて通じないとき](docs/manual.en.md#open)。** DNS 経由のトンネルや通話用サーバー（TURN）を使います。
- **[見知らぬ人が Tor を使えるように手伝う](docs/manual.en.md#open)。** 時間を決めて、暗号化された通信をパソコン経由で中継できます。
- **[お使いの通信会社で使える方法を知らせる](docs/manual.en.md#open)。** 個人情報を含まない文章を、投稿前に確認できます。

まずはボタンひとつからお試しください。始めるときに、ここにある機能は必要ありません。

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## 目的から探すガイド

どこから始めるか迷っていますか？[4 つの質問で必要なページが見つかります](docs/start/choose.ja.md)。

- **サイトを開く：** [このパソコンで](docs/start/connect.ja.md) · [Android で](docs/start/phone-android.ja.md) · [iPhone で](docs/start/phone-iphone.ja.md) · [自分のプロキシ経由で](docs/start/own-proxy.ja.md) · [AI サービス](docs/start/ai-services.ja.md) · [Telegram](docs/start/telegram.ja.md) · [パソコン全体で](docs/start/whole-computer.ja.md)
- **プロキシ：** [無料のものを探す](docs/start/find-free-proxies.ja.md) · [プロキシ経由で接続](docs/start/free-proxies-vpn.ja.md) · [リストをチェック](docs/start/check-my-list.ja.md) · [プログラム用のひとつのアドレス](docs/start/one-address.ja.md) · [スクリプト、AI エージェント、n8n](docs/start/api-mcp-n8n.ja.md)
- **アプリを人に渡す：** [インターネットなしで](docs/start/without-internet.ja.md)
- **お困りですか：** [動かない](docs/start/it-does-not-work.ja.md) · [サイトが開かない](docs/start/site-does-not-open.ja.md) · [一部のサイトしか開かない](docs/start/allowed-sites-only.ja.md) · [新しいパソコンへ移す](docs/start/new-computer.ja.md) · [アプリを削除する](docs/start/remove-the-app.ja.md)
- **上級者向け：** [自分のサーバー](docs/start/i-have-a-key.ja.md) · [新しいサーバー](docs/start/own-server.ja.md) · [自分の入口サーバー](docs/start/own-entry-server.ja.md) · [インターネットを共有](docs/start/help-relatives.ja.md)

[使い方ガイド](docs/manual.en.md) · [すべてのドキュメント](https://davidvoitenko.github.io/proxy-workbench/guides.ja.html) · [ウェブサイト](https://davidvoitenko.github.io/proxy-workbench/)

## 使い始める前に知っておきたいこと

- どのネットワークでも使える方法はありません。アプリはいくつか試しますが、使える方法が見つからないこともあります。
- このプロジェクトはサーバーを運営せず、何も販売していません。無料サーバーやプロキシは見知らぬ人のものです。そこではパスワードを入力したり、銀行を利用したりしないでください。
- VPN はサイトからあなたのアドレスを隠しますが、サーバーの持ち主には見えます。
- チェックに合格しても、その時点でそのサイトが使えたことを示すだけです。
- VPN やブロックされたサイトに関する法律は国によって異なります。お住まいの国で適用される法律を確認してください。
- Android アプリは Android 10 と 14 のエミュレーターでテストし、実機 1 台で接続しました。実際にブロックがあるネットワークではまだ試していません。
- パソコン版 VPN は実際のコア、Ubuntu サーバー、Tor ネットワークでテストしましたが、実際にブロックがあるネットワークではまだ試していません。[テスト内容](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## プライバシー

アカウント、利用状況の分析、自動クラッシュレポートはありません。リンクや結果はパソコンに保存されます。<br>
接続先のサイト、サーバー、プロキシにはリクエストが見えます。[データの保存場所](docs/privacy.md)

## 開発者の方へ

Python 3.11 以降、ローカルのウェブ画面、Android ネイティブアプリを使っています。[コードの構成とテスト方法](CONTRIBUTING.ja.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [開発計画](docs/next.ja.md) · [変更履歴](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

お住まいの国で使えるもの、使えないものを教えてください：[ディスカッション](https://github.com/DavidVoitenko/proxy-workbench/discussions)（どの言語でもかまいません）。コードを書きたい方は[はじめやすい課題](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)をご覧ください。必要なファイルと確認方法が書かれています。手順は[CONTRIBUTING.md](CONTRIBUTING.ja.md)にあります。

協力してくださったすべての方に感謝します：

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## ライセンス

[MIT](LICENSE)。Android アプリには、別のライセンス [GPL-3.0](native/android-vpn/LICENSE) が適用されます。
