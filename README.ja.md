<!-- Generated. Edit packaging/readme/ja.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <b>日本語</b> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="docs/assets/icon.png" alt="" width="88">

# Proxy Workbench

### 無料 VPN と無料プロキシをひとつのアプリで。<br>ボタンひとつで使えます。アカウントも不要です。

**Free VPN.** One button looks for a way to open blocked sites. Computer and Android.

**Free proxies.** For programs, scripts and tests. Computer and Android.

**Free search and check.** Only the proxies that work right now stay.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=%E3%83%90%E3%83%BC%E3%82%B8%E3%83%A7%E3%83%B3&amp;color=0f9d6b" alt="バージョン" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=%E3%83%80%E3%82%A6%E3%83%B3%E3%83%AD%E3%83%BC%E3%83%89%E6%95%B0&amp;color=0f9d6b" alt="ダウンロード数" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=%E3%83%A9%E3%82%A4%E3%82%BB%E3%83%B3%E3%82%B9&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="ライセンス" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/readme/connected-dark.ja.webp"><img src="docs/assets/screenshots/readme/connected-light.ja.webp" alt="「ネット」の画面。接続中で、国名と大きな丸いボタンが表示されています" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/readme/quick-start-found-dark.ja.webp"><img src="docs/assets/screenshots/readme/quick-start-found-light.ja.webp" alt="アプリが使えるプロキシを見つけ、「コピー」ボタンが表示されています" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="docs/assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="docs/assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="docs/assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="docs/assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html"><img src="docs/assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file). An iPhone connects with the help of a computer.</sub>

**[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=ja)** · [All files](#download) · [Is it safe?](#know) · [Guides](#guides) · [Everything it can do](#everything)

</div>

> **Why is it free?** The app uses open servers of other people. We sell nothing and collect nothing. **One rule:** do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. アプリを開き、<b>ネット</b>を選びます。
2. <b>接続</b>を押します。初回は、無料の他人のサーバーを使ってよいか、アプリが一度だけ確認します。
3. <b>接続しました</b>または<b>オン（サーバーなし）</b>と表示されたら、サイトを開きます。

**[接続方法を順番に見る →](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)**

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html"><img src="docs/assets/screenshots/readme/android-on.webp" alt="スマートフォンの Workbench VPN：接続中、国、速度" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html"><img src="docs/assets/screenshots/readme/android-countries.webp" alt="Workbench VPN の国の画面：国ごとの応答速度を棒グラフで表示" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html"><img src="docs/assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN の自分のプロキシ画面：「確認して接続」ボタン" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. <b>チェック</b>を選び、確認してよいサイトを入力します。空欄のままでもかまいません。
2. <b>検索</b>を押します。そのサイトを実際に開けたプロキシだけが残ります。
3. <b>コピー</b>を押すか、プロキシを自動で切り替えるアドレスをプログラムに渡します。

On an Android phone: **More → Free proxies → Find proxies**.

**[プロキシの探し方を順番に見る →](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html)**

<a id="know"></a>

## 使い始める前に知っておきたいこと

| You use | 開いたサイトを見られる人 | 向いている用途 |
| --- | --- | --- |
| **無料の他人のサーバー**<br><sub>無料</sub> | サーバーの運営者。無料プロキシを使う場合やサーバーを使わない場合は、インターネットプロバイダーにも見えます | サイト、ニュース、動画。パスワード入力や銀行の利用には向きません<br>**Never:** passwords and the bank |
| **自分のプロキシ**<br><sub>サービス提供者が決めた料金</sub> | 販売元とインターネットプロバイダー | 普段使い、固定アドレス、使う国を選びたいとき<br>**Never:** passwords without HTTPS |
| **自分のサーバー（上級者向け）**<br><sub>ホスティング会社に払う小さなサーバーの利用料</sub> | ホスティング会社はアクセス先を見られ、支払った人もわかります | 普段使い、メールや仕事、家族との共有<br>**Never:** giving its link to strangers |

**Your address is not always hidden.** The app may find a way without a server. If the screen says **On, without a server**, sites see your real address and your provider sees which sites you open. To rule this out, tick [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html). With a server, sites see its address, but its owner sees yours.

<details>
<summary><b>What else to know</b></summary>

- どのネットワークでも使える方法はありません。アプリはいくつか試しますが、使える方法が見つからないこともあります。
- このプロジェクトはサーバーを運営せず、何も販売していません。無料サーバーやプロキシは見知らぬ人のものです。そこではパスワードを入力したり、銀行を利用したりしないでください。
- The owner of a free server or proxy can read and change pages without HTTPS.
- チェックに合格しても、その時点でそのサイトが使えたことを示すだけです。
- VPN やブロックされたサイトに関する法律は国によって異なります。お住まいの国で適用される法律を確認してください。
- Android アプリは Android 10 と 14 のエミュレーターでテストし、実機 1 台で接続しました。実際にブロックがあるネットワークではまだ試していません。
- The VPN on the computer was tested with a real core, a real Ubuntu server and the real Tor network, but not in a network with real blocking either.

アカウント、利用状況の分析、自動クラッシュレポートはありません。リンクや結果はパソコンに保存されます。 接続先のサイト、サーバー、プロキシにはリクエストが見えます。[データの保存場所](docs/privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this source code and signs a record of it. Check your file: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- **Closed networks in a laboratory, not in a real network.** A Linux machine filters the line as such networks do, and both apps have only their one button. Behind three kinds of filters the phone got out in about 2 seconds, and in about 12 where only approved sites open, as long as its reserve held a living server at an approved address. When everything but a few sites is closed for you, nobody gets out. [How it is built and what it does not prove](https://github.com/DavidVoitenko/proxy-workbench/blob/main/packaging/closed_networks/README.md)
- [What was tested and what was not (in Russian)](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel). Nobody from outside has audited the app yet.
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

At the first connection the app on a computer also downloads [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program of the MetaCubeX authors that carries the VPN: about 20 MB, from GitHub or a copy at SourceForge. It accepts only the exact file whose checksum is written in our code.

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

Somebody sent you the file in a chat? Take it from this page instead, or compare the checksum first. For experienced people: GitHub keeps a record that each file was built from this code. `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench` checks it.

[システムの警告に対処してファイルを開く手順](docs/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. お使いの Mac の種類は？Apple メニューの <b>この Mac について</b>にチップまたはプロセッサ名が表示されます。 更新する前に、[データのコピーを保存](docs/storage.md#move-to-another-computer)<sup>EN</sup>してください。アプリを終了し、データフォルダー全体を手動でコピーします。内蔵のコピー機能では、VPN のリンク、自分のサーバー、保存したプロキシはコピーされません。

</details>

| システム | ダウンロード |
| --- | --- |
| <b>Android</b> 10 以降（ARM64、ほとんどのスマートフォン） | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html) |
| <b>iPhone</b> | [アプリを使わない 3 つの接続方法](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html) |
| <b>Windows</b>（x64、ほとんどのパソコン） | [インストーラー](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [インストール不要の ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| <b>Mac</b>、Apple チップ（M1 以降） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| <b>Mac</b>、Intel プロセッサ | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| <b>Linux</b> | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Python 3.11 以降が使えるシステム | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [セットアップ](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[すべてのダウンロード](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [ソースコード](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

**Did the app help you?** Press ☆ at the top of the [project page](https://github.com/DavidVoitenko/proxy-workbench): that is how other people find it. The app works the same without it.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/buttons/star.svg" height="44" alt="Star"></a>

GitHub が開けない人には、[インターネットなしでアプリを渡せます](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。

---

<a id="everything"></a>

# できること

## Simple

| VPN | <sub>パソコンで</sub> | <sub>Android スマートフォンで</sub> |
| --- | :---: | :---: |
| ボタンひとつでブロックされたサイトを開く | ✓ | ✓ |
| 国を選ぶ | ✓ | ✓ |
| 速度やアドレスの安全性、VPN を通らない通信がないかを確認する | ✓ | ✓ |
| 自分のプロキシ経由で接続する | ✓ | ✓ |
| AI サービスが受け付ける接続方法を探す | ✓ | ✓ |
| サイトが開かない理由を調べる | ✓ | ✓ |
| 銀行は VPN の対象外にする | ✓ | ✓ |
| 選んだプログラムを VPN の対象外にする | ✓ | ✓ |
| 許可されたサイトだけ開けるネットワークに備えて、サーバーを保存する | ✓ | ✓ |
| インターネットなしでアプリを渡す | ✓ | ✓ |
| 再起動後にもう一度接続する | ✓ | ✓ |
| 接続が切れたら知らせる | ✓ | ✓ |
| サーバーなしで Telegram を使えるようにする | ✓ | – |
| 接続中に広告と追跡をブロックする | ✓ | – |
| 使いたくない国を対象外にする | ✓ | – |
| ゲーム機、テレビ、ルーターを接続する | ✓ | – |
| Find every tool on one page | ✓ | – |
| Move to another computer with one file | ✓ | – |

| Proxies | <sub>パソコンで</sub> | <sub>Android スマートフォンで</sub> |
| --- | :---: | :---: |
| 無料プロキシを探し、自分のサイトでチェックする | ✓ | ✓ |
| Connect through one of them | ✓ | ✓ |
| Choose their country | ✓ | ✓ |
| Check them on your own site | ✓ | – |
| Check your own list: site, country, reason | ✓ | – |
| アプリを削除する前に、設定をすべて元に戻す | ✓ | – |

For everybody. Tap a line to see the functions and their guides.

<details>
<summary><b>パソコンの VPN</b> · <b>17</b></summary>

- <b>[ボタンひとつ](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。</b> アプリが使える方法を探します。サーバーを使わない方法、無料サーバー、チェック済みの無料プロキシを試します。
- **[Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>.** The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- **[Leave out countries](docs/internet-connection.md)<sup>EN</sup>** where you do not want to be, for example your own.
- **[Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>.** One button shows the speed, how sites see the address and whether anything goes past the VPN.
- <b>[自分のプロキシ](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.ja.html)。</b> 販売元から届いた情報を貼り付け、<b>確認して接続</b>を押します。
- <b>[サーバーが使えなくなったら](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)、</b> 次に使えるサーバーへ切り替えます。無料サーバーを許可していれば、そのひとつに切り替わることもあります。
- <b>[パソコン全体かブラウザーか](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html)。</b> スイッチを入れるとすべてのプログラムが VPN を使います。オフならブラウザーと大半のプログラムが対象です。
- **[A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>.** The computer gives a PlayStation, a Switch or a TV an address, and a router a file. Not yet tried on real devices.
- <b>[接続するサイト](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html)。</b> すべて、一覧にあるサイトだけ、または銀行など一覧にあるサイト以外のすべてを選べます。
- **[Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>.** Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- **[Block ads and trackers](docs/internet-connection.md)<sup>EN</sup>.** Off at first. Ads inside videos may stay.
- <b>[アドレスを常に隠す](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。</b> サーバーを使わない方法はスキップします。<b>パソコン全体</b>がオフの場合、ブラウザー内の通話や一部のプログラムは VPN を通らないことがあります。
- <b>[接続が切れたら通信を止める](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html)。</b> 初期設定ではオフです。ブラウザーのサイトは VPN 経由になるまで待ちます。すべてのプログラムで有効にするには、<b>パソコン全体</b>もオンにしてください。
- **[A message when the connection is lost](docs/internet-connection.md)<sup>EN</sup>,** also while the page is closed.
- <b>[再起動後に再接続](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)</b>するには、<b>パソコン起動時に自動接続</b>にチェックを入れます。<b>パソコン全体</b>がオンの場合は、毎回システムの許可が必要なため、<b>接続</b>を押してください。
- <b>[Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.ja.html)。</b> サーバーもアカウント登録も使わずに、メッセージを受け取れます。
- <b>[サイトが開かない理由](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.ja.html)。</b> アドレスを入力すると、原因をわかりやすく表示し、役立つ可能性のあるボタンを案内します。

</details>

<details>
<summary><b>プロキシ</b> · <b>8</b></summary>

- **[Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html).** **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- <b>[さまざまな形式のプロキシ](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.ja.html)。</b> 1 行のアドレス、表、提供者からのメッセージ、リンクを貼り付けられます。
- <b>[無料プロキシ経由で VPN に接続](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.ja.html)。</b> 指定したサイトをプロキシ経由で開けるときだけ接続します。
- <b>[指定したサイトでチェック](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.ja.html)。</b> 実際にリクエストを送り、好きな回数だけチェックして、期待した応答か確認します。
- **[Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>** of every proxy that works, with each search.
- **[Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>** after one free download of the country database on the page **Sources**.
- **[Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>** with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- <b>[失敗の理由](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。</b> 応答なし、パスワード違い、サイト側の拒否などを説明します。

</details>

<details>
<summary><b>Android</b> · <b>9</b></summary>

- <b>[スマートフォンでも同じボタン](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)。</b> パソコンもアカウントも使わず、専用アプリで接続できます。
- **[Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>.** The fastest one or any country of the free lists.
- **[Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>.** Speed, a clean address and leaks.
- **[AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html).** The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- **[Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html).** Up to 30 that work now, by country. Copy them or connect through one.
- <b>[VPN を使うアプリ](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)。</b> 銀行アプリなどを VPN の対象外にできます。
- <b>[自分のプロキシ](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)。</b> 販売元から届いた情報を貼り付けるか、コードを読み取ります。
- <b>[サイトが開かないとき](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html)</b> は、スマートフォンが理由を調べます。
- <b>[身近な人に渡す](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。</b> インターネットがなくても、スマートフォンからスマートフォンへアプリを渡せます。

Android アプリは Android 10 と 14 のエミュレーターでテストし、実機 1 台で接続しました。実際にブロックがあるネットワークではまだ試していません。

</details>

<details>
<summary><b>iPhone、3 つの接続方法</b> · <b>3</b></summary>

- <b>[自分のものを使わない](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)。</b> パソコンが無料サーバーを探し、自動で更新される一覧をスマートフォンに渡します。
- <b>[アプリを使わない](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)。</b> iPhone を同じ Wi-Fi のパソコンにつないでインターネットを使います。
- <b>[自分のプロキシを使う](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)。</b> パソコンでコードを読み取れば、その後はパソコンなしで使えます。

これらの方法は、実機の iPhone ではまだ試されていません。

</details>

<details>
<summary><b>AI サービス</b> · <b>2</b></summary>

- <b>[実際にチェック](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html)。</b> ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney、Mistral が、お使いのアドレスや国から使えるか調べます。
- <b>[使える方法を探して接続](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html)。</b> 必要なサービスを選ぶと、すべてで使えるアドレスをアプリが探します。

</details>

<details>
<summary><b>許可されたサイトだけ開けるネットワーク</b> · <b>2</b></summary>

- <b>[確認する](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.ja.html)。</b> 該当するネットワークか確認できます。現在、アプリが把握している許可サイトは1か国分のみです。手動での確認方法はガイドをご覧ください。
- <b>[備えておく](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.ja.html)。</b> ネットワークがまだ開いているうちに、ダウンロードできなくなったとき用の稼働中サーバーを最大 200 個保存します。

このようなネットワークから抜け出す方法は保証できません。通信事業者や地域によって異なり、日ごとに変わります。

</details>

<details>
<summary><b>ほかの人のために</b> · <b>3</b></summary>

- <b>[インターネットなしでアプリを渡す](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。</b> USB メモリ、Wi-Fi、画面のコードを使えます。
- <b>[パスワードで保護](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)。</b> 使えるサーバーを保護されたファイルひとつにまとめて渡せます。
- <b>[スマートフォンを接続](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html)</b>するには QR コードを使います。

</details>

<details>
<summary><b>使いやすさとプライバシー</b> · <b>7</b></summary>

- <b>12 言語</b>に対応。ダークテーマとライトテーマを選べます。
- **[All tools on one page](docs/all-tools.md)<sup>EN</sup>,** with a search for what you want to do.
- <b>[アプリは自動で更新](docs/auto-update.md)<sup>EN</sup></b>し、ファイルも事前に確認します。Mac では最後の操作が必要で、Android では確認を求められることがあります。この機能はオフにもできます。
- <b>アカウント不要</b>。利用状況の統計も集めません。
- <b>[リンクと結果はパソコンに保存](docs/privacy.md)<sup>EN</sup></b>され、設定と同じフォルダーにまとまっています。
- <b>[別のパソコンへ移す](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.ja.html)。</b> アプリを終了し、データフォルダー全体を手動でコピーします。内蔵のコピー機能では、VPN のリンク、自分のサーバー、保存したプロキシはコピーされません。
- **[Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.ja.html).** One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## 上級者向け

You do not need any of this to begin.

**What it can do, on a computer:**

- プログラム用のひとつのアドレス。その先ではプロキシが切り替わります
- 自分のプロキシのアドレスを数分ごとに変える
- ブラウザープロファイルごとに別のアドレスを使う
- Save as TXT, CSV, JSON, PAC, Clash or sing-box
- API、MCP、n8n、Docker

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>10</b></summary>

- <b>[自分のサーバーに接続](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.ja.html)。</b> VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、AnyTLS、WireGuard、AmneziaWG のリンクやサブスクリプションに対応しています。
- <b>[新しいサーバーをまとめて設定](https://davidvoitenko.github.io/proxy-workbench/start/own-server.ja.html)。</b> Debian または Ubuntu のサーバーを借りてください。アプリが変更内容を表示してから設定します。
- <b>[インターネットを共有](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.ja.html)。</b> 身近な人があなたのパソコン経由で接続できます。1 日あたりの上限は自分で決められます。
- <b>[自分の入口サーバー](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.ja.html)。</b> 7 つの手順で設定します。追加料金を払う前にアドレスをチェックできます。
- <b>[Tor](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。</b> パソコンに Tor Browser が必要です。Tor をブロックするネットワーク向けのブリッジも使えます。
- <b>[Cloudflare WARP](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。</b> Cloudflare の規約に同意すると、アプリが無料のリンクを取得します。
- <b>[Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> ご自身で用意した Psiphon のコンソール版と設定ファイルに対応しています。
- <b>[ほかの方法がすべて通じないとき](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> DNS 経由のトンネルや通話用サーバー（TURN）を使います。
- <b>[見知らぬ人が Tor を使えるように手伝う](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 時間を決めて、暗号化された通信をパソコン経由で中継できます。
- <b>[お使いの通信会社で使える方法を知らせる](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 個人情報を含まない文章を、投稿前に確認できます。

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- <b>[必ず開きたいサイト](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)。</b> 最大 8 つ指定すると、そのすべてを開ける方法でのみ接続します。
- <b>[時計の横のメニュー](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html)</b>は Mac で使えます。Windows では、まず<b>詳細モード</b>をオンにし、<b>使い方 → バックグラウンド層 → システムトレイアイコンを表示</b>を選んで、<b>適用</b>を押します。
- <b>[サーバーを使わずサイトを開く](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.ja.html)。</b> サイト名を分けて送るため、一部のブロックを通り抜けられることがあります。
- <b>[暗号化 DNS](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> アプリは保護された通信でサイトのアドレスを問い合わせます。返事がなければ、これまでどおりネットワークに問い合わせます。
- <b>[別のアドレス](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>。</b> 別のサーバーを使うか、自分のモデム、モバイルプロキシ、クラウドサーバー用の新しいアドレスを取得できます。

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- **[Many proxies of your own](docs/own-proxies.md)<sup>EN</sup>.** Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- <b>[自分のアドレスが伝わるか](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。</b> プロキシ経由でアクセスしたとき、サイトに自分のアドレスが伝わるか確認できます。
- <b>[偽の証明書](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.ja.html)。</b> チェックしたサイトの証明書を差し替えたことが検出されたプロキシは除外します。
- <b>[履歴](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>。</b> 前のチェック結果が残るので、長く使えるプロキシがわかります。
- <b>[スケジュール](docs/schedule-cli.md)<sup>EN</sup>。</b> 自宅のサーバーでも、設定した時刻に再チェックできます。
- <b>[有料アカウント](docs/provider-adapters.md)<sup>EN</sup>。</b> 提供者からリストを読み込み、自分のサイトで提供者を比べられます。
- <b>[家庭用ルーターでも使いやすく](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html)。</b> ルーターが新しい接続を受け付けない場合、検索を遅くして再試行します。

</details>

<details>
<summary><b>プログラム用のひとつのアドレス</b> · <b>7</b></summary>

- <b>[ひとつのアドレス](https://davidvoitenko.github.io/proxy-workbench/start/one-address.ja.html)、</b> `127.0.0.1:8899` はログイン名とパスワードを設定して使います。HTTP と SOCKS5 を受け付け、接続ごとに使えるプロキシへつなぎます。
- <b>[自動で切り替え](docs/exit-rotation.md)<sup>EN</sup></b>は、オンにすると接続失敗時や数分ごとに切り替わります。https:// のサイトで拒否された場合は、<b>今すぐ切り替える</b>を押すか、スクリプトから切り替えを指示できます。
- <b>[自分のプロキシや有料プロキシ](docs/exit-rotation.md)<sup>EN</sup></b>も使えます。有料のものには 1 日の上限を設定できます。
- <b>[モバイルプロキシ](docs/exit-rotation.md)<sup>EN</sup>。</b> アプリが提供者のリンクを開き、新しいアドレスを待ちます。
- <b>[同じアドレスを保つ](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>。</b> ログイン名にセッション名を設定すると、指定した時間は同じプロキシを使います。
- <b>[グループ](docs/group-ports.md)<sup>EN</sup>。</b> 国ごと、用途ごとにポートを分けられます。
- <b>[自宅のネットワーク](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>。</b> パスワードを設定すれば、ほかの端末からもこのアドレスを使えます。

</details>

<details>
<summary><b>書き出し</b> · <b>4</b></summary>

- <b>[ファイル](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>。</b> TXT、CSV、JSON、proxychains 用リスト、PAC ファイル、自分の形式に対応しています。
- <b>[アンチ検出ブラウザー](docs/antidetect.md)<sup>EN</sup>。</b> AdsPower、Dolphin Anty、GoLogin、Multilogin、Octo Browser、Undetectable、Incogniton、MoreLogin、Kameleo に対応しています。
- <b>[Clash と sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>。</b> これらのクライアント用に設定済みのプロファイルを作れます。
- <b>[自分の IPv6 範囲](docs/ipv6-prefix.md)<sup>EN</sup>。</b> 借りたサーバーひとつを、接続ごとに新しいアドレスを使うプロキシにできます。

</details>

<details>
<summary><b>自動化</b> · <b>8</b></summary>

- <b>[API](docs/api.md)<sup>EN</sup>。</b> ローカル HTTP 経由でチェックを開始し、結果を取得できます。
- <b>[MCP](docs/mcp-status.md)<sup>EN</sup>。</b> AI エージェント向けのローカルサーバーです。許可するまでは読み取り専用です。
- <b>[n8n](docs/n8n.md)<sup>EN</sup>。</b> コミュニティノード `n8n-nodes-proxy-workbench` を使えます。
- **[GitHub Action](docs/github-action.md)<sup>EN</sup>.** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- <b>[Docker](docs/docker.md)<sup>EN</sup>。</b> サーバーや NAS でチェック、API、ゲートウェイを動かせます。
- **[A Linux server without a screen](docs/linux-server.md)<sup>EN</sup>.** A VPN for the whole server over SSH, and a start together with the system.
- Chrome と Firefox 用の<b>[ブラウザー拡張機能](docs/browser-extension.md)<sup>EN</sup></b>もあります。[Home Assistant](docs/home-assistant.md)<sup>EN</sup>、[Grafana](docs/group-metrics.md)<sup>EN</sup>、[Crawlee](docs/crawlee.md)<sup>EN</sup>用のファイルも用意しています。
- <b>[コマンドライン](docs/guide.md)<sup>EN</sup>。</b> ほとんどの機能を端末からも使えます。Python パッケージでは `proxy-workbench --help`、Windows インストーラー版では `proxy-workbench-cli --help` を実行します。

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/readme/proxies-dark.ja.webp"><img src="docs/assets/screenshots/readme/proxies-light.ja.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The proxies are the same: the app reads such lists too. The difference is the check.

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

[All functions on one page of the website](https://davidvoitenko.github.io/proxy-workbench/features.ja.html)

<a id="guides"></a>

## 目的から探すガイド

どこから始めるか迷っていますか？[4 つの質問で必要なページが見つかります](https://davidvoitenko.github.io/proxy-workbench/start/choose.ja.html)。

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.ja.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.ja.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.ja.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.ja.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.ja.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.ja.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.ja.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- <b>プロキシ：</b> [無料のものを探す](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.ja.html) · [プロキシ経由で接続](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.ja.html) · [リストをチェック](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.ja.html) · [プログラム用のひとつのアドレス](https://davidvoitenko.github.io/proxy-workbench/start/one-address.ja.html) · [スクリプト、AI エージェント、n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.ja.html)
- <b>アプリを人に渡す：</b> [インターネットなしで](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.ja.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.ja.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.ja.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.ja.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.ja.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.ja.html)
- <b>上級者向け：</b> [自分のサーバー](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.ja.html) · [新しいサーバー](https://davidvoitenko.github.io/proxy-workbench/start/own-server.ja.html) · [自分の入口サーバー](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.ja.html) · [インターネットを共有](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.ja.html)

[使い方ガイド](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [すべてのドキュメント](https://davidvoitenko.github.io/proxy-workbench/guides.ja.html) · [ウェブサイト](https://davidvoitenko.github.io/proxy-workbench/index.ja.html)

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/edit/main/proxy_workbench/ui/i18n/ja.js) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/index.ja.html) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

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

## 開発者の方へ

The app is a service in Python on your own computer with a web page. It keeps its data in SQLite and starts Mihomo for the VPN. The Android app is separate: Java with an engine in Go that contains Mihomo.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 以降、ローカルのウェブ画面、Android ネイティブアプリを使っています。[コードの構成とテスト方法](CONTRIBUTING.ja.md) · [API](docs/api.md)<sup>EN</sup> · [MCP](docs/mcp-status.md)<sup>EN</sup> · [開発計画](docs/next.ja.md) · [変更履歴](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="license"></a>

## ライセンス

[MIT](LICENSE)。Android アプリには、別のライセンス [GPL-3.0](native/android-vpn/LICENSE) が適用されます。
