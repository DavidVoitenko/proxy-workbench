<!-- Generated. Edit packaging/readme/ja.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <b>日本語</b> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### 無料 VPN と無料プロキシをひとつのアプリで。<br>ボタンひとつで使えます。アカウントも不要です。

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=%E3%83%90%E3%83%BC%E3%82%B8%E3%83%A7%E3%83%B3&amp;color=0f9d6b" alt="バージョン" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89%E6%95%B0&amp;color=0f9d6b" alt="ダウンロード数" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=%E3%83%A9%E3%82%A4%E3%82%BB%E3%83%B3%E3%82%B9&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="ライセンス" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.ja.webp"><img src="../assets/screenshots/readme/connected-light.ja.webp" alt="「ネット」の画面。接続中で、国名と大きな丸いボタンが表示されています" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.ja.webp"><img src="../assets/screenshots/readme/quick-start-found-light.ja.webp" alt="アプリが使えるプロキシを見つけ、「コピー」ボタンが表示されています" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=ja) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. アプリを開き、<b>ネット</b>を選びます。
2. <b>接続</b>を押します。初回は、無料の他人のサーバーを使ってよいか、アプリが一度だけ確認します。
3. <b>接続しました</b>または<b>オン（サーバーなし）</b>と表示されたら、サイトを開きます。

[接続方法を順番に見る](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html"><img src="../assets/screenshots/readme/android-on.webp" alt="スマートフォンの Workbench VPN：接続中、国、速度" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN の国の画面：国ごとの応答速度を棒グラフで表示" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN の自分のプロキシ画面：「確認して接続」ボタン" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. <b>チェック</b>を選び、確認してよいサイトを入力します。空欄のままでもかまいません。
2. <b>検索</b>を押します。そのサイトを実際に開けたプロキシだけが残ります。
3. <b>コピー</b>を押すか、プロキシを自動で切り替えるアドレスをプログラムに渡します。

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[プロキシの探し方を順番に見る](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html)

<a id="know"></a>

## 使い始める前に知っておきたいこと

| You use | 開いたサイトを見られる人 | 向いている用途 |
| --- | --- | --- |
| **無料の他人のサーバー**<br><sub>無料</sub> | サーバーの運営者。無料プロキシを使う場合やサーバーを使わない場合は、インターネットプロバイダーにも見えます | サイト、ニュース、動画。パスワード入力や銀行の利用には向きません<br>**Never:** passwords and the bank |
| **自分のプロキシ**<br><sub>サービス提供者が決めた料金</sub> | 販売元とインターネットプロバイダー | 普段使い、固定アドレス、使う国を選びたいとき<br>**Never:** passwords without HTTPS |
| **自分のサーバー（上級者向け）**<br><sub>ホスティング会社に払う小さなサーバーの利用料</sub> | ホスティング会社はアクセス先を見られ、支払った人もわかります | 普段使い、メールや仕事、家族との共有<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- どのネットワークでも使える方法はありません。アプリはいくつか試しますが、使える方法が見つからないこともあります。
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- VPN やブロックされたサイトに関する法律は国によって異なります。お住まいの国で適用される法律を確認してください。

アカウント、利用状況の分析、自動クラッシュレポートはありません。リンクや結果はパソコンに保存されます。 接続先のサイト、サーバー、プロキシにはリクエストが見えます。[データの保存場所](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## 4.0.0 をダウンロード

<a id="check-the-file"></a>

<details>
<summary>Windows や macOS にファイルを止められましたか？確認して開く方法</summary>

Mac と Windows 用の 4.0.0 には発行元の署名がないため、システムに警告が表示されます。 まず、ファイルが置き換えられていないか確認します。64 文字の指紋である SHA-256 が、[SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) の該当行と一致する必要があります。 チェックサムが見つからないとき、または違うときは、<b>ファイルを開かないでください</b>。 チェックサムが一致しても、発行元が確認されたことにはなりません。

`FILE` をファイル名に置き換えてください：

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[システムの警告に対処してファイルを開く手順](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. お使いの Mac の種類は？Apple メニューの <b>この Mac について</b>にチップまたはプロセッサ名が表示されます。 更新する前に、[データのコピーを保存](../program/storage.md#move-to-another-computer)<sup>EN</sup>してください。アプリを終了し、データフォルダー全体を手動でコピーします。内蔵のコピー機能では、VPN のリンク、自分のサーバー、保存したプロキシはコピーされません。

</details>

| システム | ダウンロード |
| --- | --- |
| <b>Android</b> 10 以降（ARM64、ほとんどのスマートフォン） | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| <b>iPhone</b> | [アプリを使わない 3 つの接続方法](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html) |
| <b>Windows</b>（x64、ほとんどのパソコン） | [インストーラー](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [インストール不要の ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| <b>Mac</b>、Apple チップ（M1 以降） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| <b>Mac</b>、Intel プロセッサ | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| <b>Linux</b> | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Python 3.11 以降が使えるシステム | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [セットアップ](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[すべてのダウンロード](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [ソースコード](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

GitHub が開けない人には、[インターネットなしでアプリを渡せます](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。

---

<a id="everything"></a>

# できること

## Simple

| Function | <sub>パソコンで</sub> | <sub>Android スマートフォンで</sub> |
| --- | :---: | :---: |
| ボタンひとつでブロックされたサイトを開く | ✓ | ✓ |
| 国を選ぶ | ✓ | ✓ |
| 速度やアドレスの安全性、VPN を通らない通信がないかを確認する | ✓ | ✓ |
| 自分のプロキシ経由で接続する | ✓ | ✓ |
| AI サービスが受け付ける接続方法を探す | ✓ | ✓ |
| 無料プロキシを探し、自分のサイトでチェックする | ✓ | ✓ |
| サイトが開かない理由を調べる | ✓ | ✓ |
| 銀行は VPN の対象外にする | ✓ | ✓ |
| 必要なサイトが開けるサーバーだけを使って接続する | ✓ | ✓ |
| サーバーを 2 つ経由し、あなたと閲覧先の両方を知る持ち主が出ないようにする | ✓ | ✓ |
| サイトを偽装するサーバーを止め、暗号化されていないページを通さない | ✓ | ✓ |
| 接続中に広告と追跡をブロックする | ✓ | ✓ |
| ゲームや通話がつながるか確認する | ✓ | ✓ |
| 許可されたサイトだけ開けるネットワークに備えて、サーバーを保存する | ✓ | ✓ |
| インターネットなしでアプリを渡す | ✓ | ✓ |
| 再起動後にもう一度接続する | ✓ | ✓ |
| Android TV または Google TV のテレビで専用アプリを使う | – | ✓ |
| サーバーなしで Telegram を使えるようにする | ✓ | – |
| 使いたくない国を対象外にする | ✓ | – |
| ゲーム機、テレビ、ルーターを接続する | ✓ | – |
| Check proxies on your own site | ✓ | – |
| アプリを削除する前に、設定をすべて元に戻す | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>パソコンの VPN</b> · <b>19</b></summary>

- [ボタンひとつ](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。 アプリが使える方法を探します。サーバーを使わない方法、無料サーバー、チェック済みの無料プロキシを試します。
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [自分のプロキシ](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.ja.html)。 販売元から届いた情報を貼り付け、<b>確認して接続</b>を押します。
- [サーバーが使えなくなったら](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)、 次に使えるサーバーへ切り替えます。無料サーバーを許可していれば、そのひとつに切り替わることもあります。
- [パソコン全体かブラウザーか](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html)。 スイッチを入れるとすべてのプログラムが VPN を使います。オフならブラウザーと大半のプログラムが対象です。
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [接続するサイト](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html)。 すべて、一覧にあるサイトだけ、または銀行など一覧にあるサイト以外のすべてを選べます。
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [アドレスを常に隠す](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。 サーバーを使わない方法はスキップします。<b>パソコン全体</b>がオフの場合、ブラウザー内の通話や一部のプログラムは VPN を通らないことがあります。
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [接続が切れたら通信を止める](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html)。 初期設定ではオフです。ブラウザーのサイトは VPN 経由になるまで待ちます。すべてのプログラムで有効にするには、<b>パソコン全体</b>もオンにしてください。
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [再起動後に再接続](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)するには、<b>パソコン起動時に自動接続</b>にチェックを入れます。<b>パソコン全体</b>がオンの場合は、毎回システムの許可が必要なため、<b>接続</b>を押してください。
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.ja.html)。 サーバーもアカウント登録も使わずに、メッセージを受け取れます。
- [サイトが開かない理由](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.ja.html)。 アドレスを入力すると、原因をわかりやすく表示し、役立つ可能性のあるボタンを案内します。

</details>

<details>
<summary><b>プロキシ</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [さまざまな形式のプロキシ](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.ja.html)。 1 行のアドレス、表、提供者からのメッセージ、リンクを貼り付けられます。
- [無料プロキシ経由で VPN に接続](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.ja.html)。 指定したサイトをプロキシ経由で開けるときだけ接続します。
- [指定したサイトでチェック](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.ja.html)。 実際にリクエストを送り、好きな回数だけチェックして、期待した応答か確認します。
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [失敗の理由](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。 応答なし、パスワード違い、サイト側の拒否などを説明します。

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [スマートフォンでも同じボタン](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)。 パソコンもアカウントも使わず、専用アプリで接続できます。
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html). Up to 30 that work now, by country. Copy them or connect through one.
- [VPN を使うアプリ](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)。 銀行アプリなどを VPN の対象外にできます。
- [自分のプロキシ](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)。 販売元から届いた情報を貼り付けるか、コードを読み取ります。
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [サイトが開かないとき](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html) は、スマートフォンが理由を調べます。
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [身近な人に渡す](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。 インターネットがなくても、スマートフォンからスマートフォンへアプリを渡せます。

</details>

<details>
<summary><b>iPhone、3 つの接続方法</b> · <b>3</b></summary>

- [自分のものを使わない](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)。 パソコンが無料サーバーを探し、自動で更新される一覧をスマートフォンに渡します。
- [アプリを使わない](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)。 iPhone を同じ Wi-Fi のパソコンにつないでインターネットを使います。
- [自分のプロキシを使う](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)。 パソコンでコードを読み取れば、その後はパソコンなしで使えます。

</details>

<details>
<summary><b>AI サービス</b> · <b>2</b></summary>

- [実際にチェック](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html)。 ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney、Mistral が、お使いのアドレスや国から使えるか調べます。
- [使える方法を探して接続](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html)。 必要なサービスを選ぶと、すべてで使えるアドレスをアプリが探します。

</details>

<details>
<summary><b>許可されたサイトだけ開けるネットワーク</b> · <b>2</b></summary>

- [確認する](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.ja.html)。 該当するネットワークか確認できます。現在、アプリが把握している許可サイトは1か国分のみです。手動での確認方法はガイドをご覧ください。
- [備えておく](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.ja.html)。 ネットワークがまだ開いているうちに、ダウンロードできなくなったとき用の稼働中サーバーを最大 200 個保存します。

このようなネットワークから抜け出す方法は保証できません。通信事業者や地域によって異なり、日ごとに変わります。

</details>

<details>
<summary><b>ほかの人のために</b> · <b>3</b></summary>

- [インターネットなしでアプリを渡す](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。 USB メモリ、Wi-Fi、画面のコードを使えます。
- [パスワードで保護](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。 使えるサーバーを保護されたファイルひとつにまとめて渡せます。
- [スマートフォンを接続](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)するには QR コードを使います。

</details>

<details>
<summary><b>使いやすさとプライバシー</b> · <b>7</b></summary>

- 12 言語に対応。ダークテーマとライトテーマを選べます。
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [アプリは自動で更新](../program/auto-update.md)<sup>EN</sup>し、ファイルも事前に確認します。Mac では最後の操作が必要で、Android では確認を求められることがあります。この機能はオフにもできます。
- アカウント不要。利用状況の統計も集めません。
- [リンクと結果はパソコンに保存](../privacy.md)<sup>EN</sup>され、設定と同じフォルダーにまとまっています。
- [別のパソコンへ移す](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.ja.html)。 アプリを終了し、データフォルダー全体を手動でコピーします。内蔵のコピー機能では、VPN のリンク、自分のサーバー、保存したプロキシはコピーされません。
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.ja.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## 上級者向け

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [自分のサーバーに接続](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.ja.html)。 VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、AnyTLS、WireGuard、AmneziaWG のリンクやサブスクリプションに対応しています。
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [新しいサーバーをまとめて設定](https://davidvoitenko.github.io/proxy-workbench/start/own-server.ja.html)。 Debian または Ubuntu のサーバーを借りてください。アプリが変更内容を表示してから設定します。
- [インターネットを共有](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.ja.html)。 身近な人があなたのパソコン経由で接続できます。1 日あたりの上限は自分で決められます。
- [自分の入口サーバー](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.ja.html)。 7 つの手順で設定します。追加料金を払う前にアドレスをチェックできます。
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。 ご自身で用意した Psiphon のコンソール版と設定ファイルに対応しています。
- [ほかの方法がすべて通じないとき](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。 DNS 経由のトンネルや通話用サーバー（TURN）を使います。
- [見知らぬ人が Tor を使えるように手伝う](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。 時間を決めて、暗号化された通信をパソコン経由で中継できます。
- [お使いの通信会社で使える方法を知らせる](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。 個人情報を含まない文章を、投稿前に確認できます。

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [必ず開きたいサイト](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。 最大 8 つ指定すると、そのすべてを開ける方法でのみ接続します。
- [時計の横のメニュー](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)は Mac で使えます。Windows では、まず<b>詳細モード</b>をオンにし、<b>使い方 → バックグラウンド層 → システムトレイアイコンを表示</b>を選んで、<b>適用</b>を押します。
- [サーバーを使わずサイトを開く](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.ja.html)。 サイト名を分けて送るため、一部のブロックを通り抜けられることがあります。
- [暗号化 DNS](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。 アプリは保護された通信でサイトのアドレスを問い合わせます。返事がなければ、これまでどおりネットワークに問い合わせます。
- [別のアドレス](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。 別のサーバーを使うか、自分のモデム、モバイルプロキシ、クラウドサーバー用の新しいアドレスを取得できます。

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [自分のアドレスが伝わるか](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。 プロキシ経由でアクセスしたとき、サイトに自分のアドレスが伝わるか確認できます。
- [偽の証明書](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.ja.html)。 チェックしたサイトの証明書を差し替えたことが検出されたプロキシは除外します。
- [履歴](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。 前のチェック結果が残るので、長く使えるプロキシがわかります。
- [スケジュール](../automation/schedule-cli.md)<sup>EN</sup>。 自宅のサーバーでも、設定した時刻に再チェックできます。
- [有料アカウント](../proxies/provider-adapters.md)<sup>EN</sup>。 提供者からリストを読み込み、自分のサイトで提供者を比べられます。
- [家庭用ルーターでも使いやすく](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html)。 ルーターが新しい接続を受け付けない場合、検索を遅くして再試行します。

</details>

<details>
<summary><b>プログラム用のひとつのアドレス</b> · <b>7</b></summary>

- [ひとつのアドレス](https://davidvoitenko.github.io/proxy-workbench/start/one-address.ja.html)、 `127.0.0.1:8899` はログイン名とパスワードを設定して使います。HTTP と SOCKS5 を受け付け、接続ごとに使えるプロキシへつなぎます。
- [自動で切り替え](../gateway/exit-rotation.md)<sup>EN</sup>は、オンにすると接続失敗時や数分ごとに切り替わります。https:// のサイトで拒否された場合は、<b>今すぐ切り替える</b>を押すか、スクリプトから切り替えを指示できます。
- [自分のプロキシや有料プロキシ](../gateway/exit-rotation.md)<sup>EN</sup>も使えます。有料のものには 1 日の上限を設定できます。
- [モバイルプロキシ](../gateway/exit-rotation.md)<sup>EN</sup>。 アプリが提供者のリンクを開き、新しいアドレスを待ちます。
- [同じアドレスを保つ](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>。 ログイン名にセッション名を設定すると、指定した時間は同じプロキシを使います。
- [グループ](../gateway/group-ports.md)<sup>EN</sup>。 国ごと、用途ごとにポートを分けられます。
- [自宅のネットワーク](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>。 パスワードを設定すれば、ほかの端末からもこのアドレスを使えます。

</details>

<details>
<summary><b>書き出し</b> · <b>4</b></summary>

- [ファイル](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>。 TXT、CSV、JSON、proxychains 用リスト、PAC ファイル、自分の形式に対応しています。
- [アンチ検出ブラウザー](../gateway/antidetect.md)<sup>EN</sup>。 AdsPower、Dolphin Anty、GoLogin、Multilogin、Octo Browser、Undetectable、Incogniton、MoreLogin、Kameleo に対応しています。
- [Clash と sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>。 これらのクライアント用に設定済みのプロファイルを作れます。
- [自分の IPv6 範囲](../gateway/ipv6-prefix.md)<sup>EN</sup>。 借りたサーバーひとつを、接続ごとに新しいアドレスを使うプロキシにできます。

</details>

<details>
<summary><b>自動化</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>。 ローカル HTTP 経由でチェックを開始し、結果を取得できます。
- [MCP](../automation/mcp-status.md)<sup>EN</sup>。 AI エージェント向けのローカルサーバーです。許可するまでは読み取り専用です。
- [n8n](../automation/n8n.md)<sup>EN</sup>。 コミュニティノード `n8n-nodes-proxy-workbench` を使えます。
- [Docker](../automation/docker.md)<sup>EN</sup>。 サーバーや NAS でチェック、API、ゲートウェイを動かせます。
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- Chrome と Firefox 用の[ブラウザー拡張機能](../automation/browser-extension.md)<sup>EN</sup>もあります。[Home Assistant](../automation/home-assistant.md)<sup>EN</sup>、[Grafana](../gateway/group-metrics.md)<sup>EN</sup>、[Crawlee](../automation/crawlee.md)<sup>EN</sup>用のファイルも用意しています。
- [コマンドライン](../program/guide.md)<sup>EN</sup>。 ほとんどの機能を端末からも使えます。Python パッケージでは `proxy-workbench --help`、Windows インストーラー版では `proxy-workbench-cli --help` を実行します。

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.ja.webp"><img src="../assets/screenshots/readme/proxies-light.ja.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.ja.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.ja.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## 目的から探すガイド

どこから始めるか迷っていますか？[4 つの質問で必要なページが見つかります](https://davidvoitenko.github.io/proxy-workbench/start/choose.ja.html)。

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.ja.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.ja.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- <b>プロキシ：</b> [無料のものを探す](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html) · [プロキシ経由で接続](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.ja.html) · [リストをチェック](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.ja.html) · [プログラム用のひとつのアドレス](https://davidvoitenko.github.io/proxy-workbench/start/one-address.ja.html) · [スクリプト、AI エージェント、n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.ja.html)
- <b>アプリを人に渡す：</b> [インターネットなしで](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.ja.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.ja.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.ja.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.ja.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.ja.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.ja.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.ja.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.ja.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.ja.html)

[使い方ガイド](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [すべてのドキュメント](https://davidvoitenko.github.io/proxy-workbench/guides.ja.html) · [ウェブサイト](https://davidvoitenko.github.io/proxy-workbench/index.ja.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

お住まいの国で使えるもの、使えないものを教えてください：[ディスカッション](https://github.com/DavidVoitenko/proxy-workbench/discussions)（どの言語でもかまいません）。コードを書きたい方は[はじめやすい課題](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)をご覧ください。必要なファイルと確認方法が書かれています。手順は[CONTRIBUTING.md](../contributing/CONTRIBUTING.ja.md)にあります。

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

## 開発者の方へ

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 以降、ローカルのウェブ画面、Android ネイティブアプリを使っています。[コードの構成とテスト方法](../contributing/CONTRIBUTING.ja.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [開発計画](../development/next.ja.md) · [変更履歴](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## ライセンス

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
