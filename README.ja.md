<!-- Generated. Edit packaging/readme/ja.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="開いた庭の門から光る地球へ続く道。大きな丸い電源ボタンのあるノートパソコンとスマートフォン" width="100%"></picture>

# Proxy Workbench

**無料 VPN と無料プロキシをひとつのアプリで。ボタンひとつで使えます。アカウントも不要です。**

**接続**を押すと、アプリが使える方法を探して自動で接続します。ブロックされたサイトをブラウザーで開けます。

Windows · macOS · Linux · Android · App Store のアプリを使う iPhone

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

[システムの警告に対処してファイルを開く手順](docs/download-warnings.md#if-your-system-warns-about-a-download). お使いの Mac の種類は？Apple メニューの **この Mac について**にチップまたはプロセッサ名が表示されます。 更新する前に、[データのコピーを保存](docs/storage.md#move-to-another-computer)してください。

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

<table>
<tr>

<td width="50%" valign="top">

### ブロックされたサイトを開く

パソコンやスマートフォンで使える無料 VPN です。

**1.** アプリを開き、**自由なインターネット**を選びます。

**2.** **接続**を押します。初回は、無料の他人のサーバーを使ってよいか、アプリが一度だけ確認します。

**3.** **接続しました**と表示されたら、サイトを開きます。

<a href="docs/start/connect.ja.md"><img src="docs/assets/screenshots/open/connected.webp" alt="「自由なインターネット」の画面。接続中で、国名と大きな丸いボタンが表示されています"></a>

**[接続方法を順番に見る →](docs/start/connect.ja.md)**

</td>

<td width="50%" valign="top">

### 使えるプロキシを見つける

テストやスクリプト、プログラムで使う無料アドレスです。

**1.** **スキャン → クイックスタート**を開いて目的を選ぶか、チェックしたいサイトを入力します。

**2.** **検索してチェック**を押します。そのサイトを実際に開けたプロキシだけが残ります。

**3.** **コピー**を押すか、プロキシを自動で切り替えるアドレスをプログラムに渡します。

<a href="docs/start/find-free-proxies.ja.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="クイックスタートで使えるプロキシが見つかり、「コピー」ボタンが表示されています"></a>

**[プロキシの探し方を順番に見る →](docs/start/find-free-proxies.ja.md)**

</td>

</tr>
</table>

## 無料で使うか、自分のサーバーを使うか

どちらの方法でもアプリは無料です。どこのサーバーを使うかは自分で選べ、いつでも変更できます。

|  | 無料の他人のサーバー | 料金を払って使う VPN またはプロキシ | 自分のサーバー |
| --- | --- | --- | --- |
| **料金** | 無料 | サービス提供者が決めた料金 | ホスティング会社に払う小さなサーバーの利用料 |
| **速度** | その都度変わります。アプリが見つけた中で速いものを使います | 比較的安定しています。提供者によって異なります | 安定しています。他の人と共有しません |
| **開いたサイトを見られる人** | サーバーを運営する人 | サービス提供者 | ホスティング会社はアクセス先を見られ、支払った人もわかります |
| **向いている用途** | サイト、ニュース、動画。パスワード入力や銀行の利用には向きません | 普段使い、固定アドレス、使う国を選びたいとき | 普段使い、メールや仕事、家族との共有 |
| **始め方** | [ボタンをひとつ押す](docs/start/connect.ja.md) | [Paste the line from the seller](docs/start/own-proxy.ja.md) | [アプリに設定してもらう](docs/start/own-server.ja.md) |

## できること

### パソコンの VPN

- **[ボタンひとつ](docs/start/connect.ja.md)。** 自分のサーバー、サーバーを使わない方法、無料サーバー、チェック済みの無料プロキシ、Tor をアプリが順番に試します。
- **[国](docs/start/connect.ja.md)。** いちばん速い国か、一覧から選べます。
- **[Your own proxy](docs/start/own-proxy.ja.md).** Paste the line from the seller and press **Check and connect**.
- **[サーバーが使えなくなったら](docs/start/connect.ja.md)、** 次に使えるサーバーへ切り替えます。
- **[パソコン全体かブラウザーだけか](docs/start/whole-computer.ja.md)。** VPN を使うプログラムを選べます。
- **[接続するサイト](docs/start/whole-computer.ja.md)。** すべて、一覧にあるサイトだけ、または銀行など一覧にあるサイト以外のすべてを選べます。
- **[必ず開きたいサイト](docs/start/connect.ja.md)。** 最大 8 つ指定すると、そのすべてを開けるサーバーだけに接続します。
- **[自分のアドレスを隠す](docs/start/connect.ja.md)。** サイトに自分のアドレスが見える方法を、アプリが使わないようにします。
- **[接続が切れたら通信を止める](docs/start/whole-computer.ja.md)。** VPN を通るまでサイトを開かないようにします。自分で有効にするまでオフです。
- **[再起動後に自動で再接続](docs/start/connect.ja.md)。** 再起動前に接続していた場合に使えます。
- **[時計の横のメニュー](docs/start/connect.ja.md)。** 接続状態を確認し、アプリを開かずに切断できます。
- **[サーバーを使わずサイトを開く](docs/start/site-does-not-open.ja.md)。** サイト名を分けて送るため、一部のブロックを通り抜けられることがあります。
- **[Telegram](docs/start/telegram.ja.md)。** サーバーもアカウント登録も使わずに、メッセージを受け取れます。
- **[暗号化 DNS](docs/manual.en.md#open)。** ネットワークから、調べたサイトのアドレスを読まれたり偽られたりしないようにします。
- **[別のアドレス](docs/manual.en.md#open)。** 別のサーバーを使うか、自分のモデム、モバイルプロキシ、クラウドサーバー用の新しいアドレスを取得できます。
- **[サイトが開かない理由](docs/start/site-does-not-open.ja.md)。** アドレスを入力すると、原因をわかりやすく表示し、役立つ可能性のあるボタンを案内します。

### Android

- **[スマートフォンでも同じボタン](docs/start/phone-android.ja.md)。** パソコンもアカウントも使わず、専用アプリで接続できます。
- **[国](docs/start/phone-android.ja.md)。** いちばん速い国か、好きな国を選べます。
- **[VPN を使うアプリ](docs/start/phone-android.ja.md)。** 銀行アプリなどを VPN の対象外にできます。
- **[自分のサーバー](docs/start/phone-android.ja.md)。** リンクを貼るか、コードを読み取るか、ファイルを開きます。
- **[サイトが開かないとき](docs/start/phone-android.ja.md)** は、スマートフォンが理由を調べます。
- **[身近な人に渡す](docs/start/without-internet.ja.md)。** インターネットがなくても、スマートフォンからスマートフォンへアプリを渡せます。

新しいアプリのため、実機ではまだ試されていません。

### iPhone、3 つの接続方法

- **[自分のものを使わない](docs/start/phone-iphone.ja.md)。** パソコンが無料サーバーを探し、自動で更新される一覧をスマートフォンに渡します。
- **[アプリを使わない](docs/start/phone-iphone.ja.md)。** iPhone を同じ Wi-Fi のパソコンにつないでインターネットを使います。
- **[自分のリンクまたはサーバーを使う](docs/start/phone-iphone.ja.md)。** App Store のアプリで、パソコンに表示したコードを読み取ります。

これらの方法は、実機の iPhone ではまだ試されていません。

### AI サービス

- **[実際にチェック](docs/start/ai-services.ja.md)。** ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney、Mistral が、お使いのアドレスや国から使えるか調べます。
- **[使える方法を探して接続](docs/start/ai-services.ja.md)。** 必要なサービスを選ぶと、すべてで使えるアドレスをアプリが探します。

### 許可されたサイトだけ開けるネットワーク

- **[確認する](docs/start/allowed-sites-only.ja.md)**と、そのネットワークかどうかわかります。
- **[備えておく](docs/start/allowed-sites-only.ja.md)。** ネットワークがまだ開いているうちに、ダウンロードできなくなったとき用の稼働中サーバーを最大 200 個保存します。

このようなネットワークから抜け出す方法は保証できません。通信事業者や地域によって異なり、日ごとに変わります。

### ほかの人のために

- **[インターネットなしでアプリを渡す](docs/start/without-internet.ja.md)。** USB メモリ、Wi-Fi、画面のコードを使えます。
- **[パスワード付きのリンク](docs/start/without-internet.ja.md)。** サーバー情報を保護されたファイルひとつにまとめて渡せます。
- **[スマートフォンを接続](docs/start/phone-iphone.ja.md)**するには QR コードを使います。

### プロキシ

- **[無料リスト](docs/start/find-free-proxies.ja.md)。** 公開リスト 80 件が最初から有効です。自分のリストも追加できます。
- **[さまざまな形式のプロキシ](docs/start/own-proxy.ja.md)。** 1 行のアドレス、表、提供者からのメッセージ、リンクを貼り付けられます。
- **[無料プロキシ経由で VPN に接続](docs/start/free-proxies-vpn.ja.md)。** 指定したサイトをプロキシ経由で開けるときだけ接続します。
- **[指定したサイトでチェック](docs/start/check-my-list.ja.md)。** 実際にリクエストを送り、好きな回数だけチェックして、期待した応答か確認します。
- **[国、速度、応答時間](docs/speed-test.md)**をプロキシごとに表示します。
- **[自分のアドレスが伝わるか](docs/manual.en.md#check)。** プロキシ経由でアクセスしたとき、サイトに自分のアドレスが伝わるか確認できます。
- **[偽の証明書](docs/start/free-proxies-vpn.ja.md)。** サイトの証明書を差し替えるプロキシは除外します。
- **[失敗の理由](docs/manual.en.md#check)。** 応答なし、パスワード違い、サイト側の拒否などを説明します。
- **[履歴](docs/manual.en.md#check)。** 前のチェック結果が残るので、長く使えるプロキシがわかります。
- **[スケジュール](docs/schedule-cli.md)。** 自宅のサーバーでも、設定した時刻に再チェックできます。
- **[有料アカウント](docs/provider-adapters.md)。** 提供者からリストを読み込み、自分のサイトで提供者を比べられます。
- **[家庭用ルーターでも使いやすく](docs/start/find-free-proxies.ja.md)。** ルーターが新しい接続を受け付けない場合、検索を遅くして再試行します。

### プログラム用のひとつのアドレス

- **[ひとつのアドレス](docs/start/one-address.ja.md)、** `127.0.0.1:8899` で HTTP と SOCKS5 を受け付け、接続ごとに使えるプロキシへつなぎます。
- **[自動で切り替え](docs/exit-rotation.md)**できます。サイトに拒否されたとき、接続が切れたとき、または数分ごとに切り替わります。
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
- **[コマンドライン](docs/guide.md)。** ほとんどの機能を端末からも使えます：`proxy-workbench --help`。

### 使いやすさとプライバシー

- **12 言語**に対応。ダークテーマとライトテーマを選べます。
- **アカウント不要**。利用状況の統計も集めません。
- **[データは手元に保存](docs/privacy.md)。** リンク、設定、結果はパソコン上のひとつのフォルダーに保存されます。
- **[別のパソコンへ移す](docs/storage.md#move-to-another-computer)。** フォルダーのコピーを持っていくだけです。

### For experienced people

- **[自分のサーバーまたはプロキシ](docs/start/i-have-a-key.ja.md)。** VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、AnyTLS、WireGuard、AmneziaWG のリンクやサブスクリプションに対応しています。
- **[新しいサーバーをまとめて設定](docs/start/own-server.ja.md)。** Debian または Ubuntu のサーバーを借りてください。アプリが変更内容を表示してから設定します。
- **[インターネットを共有](docs/start/help-relatives.ja.md)。** 身近な人があなたのパソコン経由で接続できます。1 日あたりの上限は自分で決められます。
- **[自分の入口サーバー](docs/start/own-entry-server.ja.md)。** 7 つの手順で設定します。追加料金を払う前にアドレスをチェックできます。
- **[Tor](docs/start/connect.ja.md)。** パソコンに Tor Browser が必要です。Tor をブロックするネットワーク向けのブリッジも使えます。
- **[Cloudflare WARP](docs/start/connect.ja.md)。** Cloudflare の規約に同意すると、アプリが無料のリンクを取得します。
- **[Psiphon](docs/manual.en.md#open)。** すでに使っている Psiphon アプリを、接続方法のひとつとして使えます。
- **[ほかの方法がすべて通じないとき](docs/manual.en.md#open)。** DNS経由のトンネルや通話用サーバー（TURN）を使います。詳しい方向けです。
- **[見知らぬ人が Tor を使えるように手伝う](docs/manual.en.md#open)。** 時間を決めて、暗号化された通信をパソコン経由で中継できます。
- **[お使いの通信会社で使える方法を知らせる](docs/manual.en.md#open)。** 個人情報を含まない文章を、投稿前に確認できます。

You do not need any of this to begin. Try the one button first.

## 目的から探すガイド

どこから始めるか迷っていますか？[4 つの質問で必要なページが見つかります](docs/start/choose.ja.md)。

- **Open sites:** [on this computer](docs/start/connect.ja.md) · [on Android](docs/start/phone-android.ja.md) · [on an iPhone](docs/start/phone-iphone.ja.md) · [through my own proxy](docs/start/own-proxy.ja.md) · [AI services](docs/start/ai-services.ja.md) · [Telegram](docs/start/telegram.ja.md) · [for the whole computer](docs/start/whole-computer.ja.md)
- **プロキシ：** [無料のものを探す](docs/start/find-free-proxies.ja.md) · [プロキシ経由で接続](docs/start/free-proxies-vpn.ja.md) · [リストをチェック](docs/start/check-my-list.ja.md) · [プログラム用のひとつのアドレス](docs/start/one-address.ja.md) · [スクリプト、AI エージェント、n8n](docs/start/api-mcp-n8n.ja.md)
- **Give the app to somebody:** [without internet](docs/start/without-internet.ja.md)
- **困ったとき：** [うまくいかない](docs/start/it-does-not-work.ja.md) · [サイトが開かない](docs/start/site-does-not-open.ja.md) · [一部のサイトしか開かない](docs/start/allowed-sites-only.ja.md)
- **For experienced people:** [your own server](docs/start/i-have-a-key.ja.md) · [a new server](docs/start/own-server.ja.md) · [your own entry server](docs/start/own-entry-server.ja.md) · [share your internet](docs/start/help-relatives.ja.md)

[使い方ガイド](docs/manual.en.md) · [すべてのドキュメント](docs/README.md) · [ウェブサイト](https://davidvoitenko.github.io/proxy-workbench/)

## 使い始める前に知っておきたいこと

- どのネットワークでも使える方法はありません。アプリはいくつか試しますが、使える方法が見つからないこともあります。
- このプロジェクトはサーバーを運営せず、何も販売していません。無料サーバーやプロキシは見知らぬ人のものです。そこではパスワードを入力したり、銀行を利用したりしないでください。
- VPN はサイトからあなたのアドレスを隠しますが、サーバーの持ち主には見えます。
- チェックに合格しても、その時点でそのサイトが使えたことを示すだけです。
- VPN やブロックされたサイトに関する法律は国によって異なります。お住まいの国で適用される法律を確認してください。
- VPN は実際のコア、Ubuntu サーバー、Tor ネットワークでテストしました。実際の規制があるネットワークやスマートフォンではまだ試していません。[テスト内容](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## プライバシー

アカウント、利用状況の分析、自動クラッシュレポートはありません。リンクや結果はパソコンに保存されます。<br>
接続先のサイト、サーバー、プロキシにはリクエストが見えます。[データの保存場所](docs/privacy.md)

## 開発者の方へ

Python 3.11 以降、ローカルのウェブ画面、Android ネイティブアプリを使っています。[コードの構成とテスト方法](CONTRIBUTING.ja.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [開発計画](docs/next.ja.md) · [変更履歴](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## 協力する

お住まいの国で使えるもの、使えないものを教えてください：[ディスカッション](https://github.com/DavidVoitenko/proxy-workbench/discussions)（どの言語でもかまいません）。コードを書きたい方は[はじめやすい課題](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)をご覧ください。必要なファイルと確認方法が書かれています。手順は[CONTRIBUTING.md](CONTRIBUTING.ja.md)にあります。

協力してくださったすべての方に感謝します：

[![協力してくださった方々](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## ライセンス

[MIT](LICENSE)。Android アプリには、別のライセンス [GPL-3.0](native/android-vpn/LICENSE) が適用されます。
