<!-- Generated. Edit packaging/readme/ja.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**1 つの無料アプリで 2 つのことができます。お住まいの場所でブロックされているサイトを開くことと、本当に使えるプロキシを見つけることです。** お使いのパソコンで動き、応答するサーバーやプロキシを見つけて、ブラウザーやほかのプログラムの通信をそこに通します。オープンソースで、アカウントは要りません。

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · **日本語** · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### ブロックされたサイトを開く

ニュースやメッセージアプリなどのサービスが、お使いのネットワークで開けないときに使います。

**1.** **自由なインターネット**にキーを貼り付けて、**キーを追加**を押します。キーとは、VPN サービスや知人、自分のサーバーから受け取る `vless://…` のような 1 行の文字列です。

**2.** **接続**（初回は**ダウンロードして接続**）を押して、**接続しました**と表示されるまで待ちます。

**3.** キーがないときは、**キーを持っていません**を押して、別の方法を選びます。

**[ダウンロード →](#download)**

</td>

<td width="50%" valign="top">

### 使えるプロキシを見つける

プロキシは、あなたのリクエストを別のアドレスからサイトに届けます。動作テスト、スクリプト、自宅サーバー向けです。

**1.** **スキャン → クイックスタート**を開き、プロキシの用途を選ぶか、テストしてもよいサイトを入力します。

**2.** **検索してチェック**を押します。アプリが公開リストのアドレスを、最長 3 分間テストします。

**3.** **コピー**を押すか、**ローテーションゲートウェイ**にあるアドレス 1 つを、お使いのプログラムに設定します。

**[デモを試す →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[4.0.0 をダウンロード](#download)** · [ユーザーガイド](docs/manual.en.md) · [すべてのガイド](docs/README.md) · [ウェブサイト](https://davidvoitenko.github.io/proxy-workbench/)

## できること

### ブロックされたサイトを開く

- **[キーとサブスクリプション](docs/start/i-have-a-key.md)。** VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC、WireGuard に対応しています。アプリがいちばん速いものを使い、使えなくなったら切り替えます。
- **サイトを選べます。** キーに通すものは、自分で決められます：すべて、一覧に入れたサイトだけ、一覧に入れたサイト（銀行など）以外のすべて。
- **[キーがないとき](docs/start/no-key.md)。** 一部のサイトを直接開く、[Telegram](docs/start/telegram.md) のメッセージをまた使えるようにする、Cloudflare WARP、公開サーバー、Tor（Tor Browser のインストールが必要）を使う、といった方法があります。
- **[サイトが開かない理由](docs/start/site-does-not-open.md)。** 考えられる理由と、役に立つ可能性がある方法を示します。[許可されたサイトしか開けない](docs/start/allowed-sites-only.md)場合についても説明しています。
- **[自分のサーバー](docs/start/own-server.md)。** Debian か Ubuntu の入ったサーバーを借ります。アプリは変更する内容をすべて表示してから、サーバーを設定します。
- **スマホと家族。** [Android](docs/start/phone-android.md)、[iPhone](docs/start/phone-iphone.md)、[USB メモリーに入れたアプリ](docs/start/without-internet.md)。プロバイダーが外からの接続を通す場合は、[あなたのインターネットを身近な人に](docs/start/help-relatives.md)使ってもらえます。
- **[うまくいきませんか？](docs/start/it-does-not-work.md)** 表示されたメッセージを探して、何を押せばよいかを確認してください。

### 使えるプロキシを見つける

- **[集める](docs/start/find-free-proxies.md)。** 112 件の公開リストが最初からオンになっています。[自分のリスト](docs/start/check-my-list.md)や有料プロキシも追加できます。
- **チェックする。** テストしてもよいサイトに実際のリクエストを送り、応答時間と国、失敗したときは毎回その理由を表示します。パソコンや NAS で、スケジュールに沿ってチェックすることもできます。
- **[使う](docs/start/one-address.md)。** 1 つのアドレス `127.0.0.1:8899` で HTTP と SOCKS5 を受け付け、プロキシを自動で入れ替えます。TXT、CSV、JSON に書き出せます。
- **[自動化する](docs/start/api-mcp-n8n.md)。** スクリプト、AI エージェント、n8n から使えます。

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="すべてのプロキシの応答時間とチェック結果が並ぶ、Proxy Workbench の結果の表" width="900"></a>

*プロキシをチェックした結果です。 スクリーンショットをクリックすると、サンプルデータで画面を試せます。*

<a id="download"></a>

## 4.0.0 をダウンロード

Windows と Mac では、ほかに何もインストールする必要はありません。 ブロックされたサイトに初めて接続するときに、GitHub から部品を 1 つ、約 20 MB ダウンロードします。 更新する方は、先に[データのコピーを保存](docs/storage.md#copy-a-workspace-in-desktop)してください。

> **4.0.0 の Mac 版と Windows 版には、発行元の署名がありません。** そのため、Windows と macOS が警告を表示します。 まず、ファイルがすり替えられていないことを確認してください。SHA-256 は 64 文字からなるファイルの「指紋」で、[SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) にあるそのファイルの行と一致していなければなりません。 チェックサムが見つからないとき、または違うときは、**ファイルを開かないでください**。 チェックサムが一致しても、発行元が確認されたことにはなりません。 [システムが警告を表示したときの対処](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>SHA-256 の確認方法</summary>

`FILE` の部分をファイル名に置き換えてください。

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

お使いのシステムの行で、最初のファイルを選んでください。Mac のチップやプロセッサの名前は、Apple メニューの**このMacについて**に表示されます。

| システム | ダウンロード |
| --- | --- |
| Windows（x64、ほとんどのパソコン） | [インストーラー](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ポータブル版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac、Apple のチップ（M1 以降） | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac、Intel プロセッサ | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10 以降（ARM64、ほとんどのスマホ） | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux、Python 3.11 以降 | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [インストール手順](docs/manual.en.md#install) |

[すべてのファイル](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [ソースコード](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## 約束できないこと

- どのネットワークでも使える方法はありません。許可されたサイトしか開けない場所では、サーバーのアドレス、地域、通信会社によって結果が変わります。
- このプロジェクトはサーバーを運営せず、キーも売りません。公開サーバーと無料プロキシを運営しているのは、見知らぬ人です。それらを通しているときは、絶対にパスワードを入力したり、銀行のサイトを開いたりしないでください。
- 匿名になるわけではありません。サーバーの持ち主には、あなたがどのサイトを開いたかが見えます。また、サーバーを貸している会社は、たいてい誰が借りているかを知っています。
- チェックの合格は、そのサイトで、その時点で使えたという意味です。
- VPN やブロックされたサイトについての法律は、国によって違い、変わることもあります。自分に何が当てはまるかを、先に確認してください。
- すべてを実際のネットワークでテストしたわけではありません。Android アプリは、実際のスマホで一度も試していません。これまでの結果（ロシア語）：[プロキシ](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)、[VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)。

## プライバシー

アカウントも、利用状況の分析も、自動のエラー報告もありません。キーと結果は、お使いのパソコンに残ります。<br>
接続先のサイト、サーバー、プロキシには、あなたのリクエストが見えます。[くわしく](docs/privacy.md)

## 開発者の方へ

- **[API](docs/api.md)。** ローカルの HTTP でチェックを開始し、結果を読み取れます。
- **[MCP](docs/mcp-status.md)。** AI エージェント用のローカルサーバーです。最初の設定では読み取り専用です。
- **[n8n](docs/n8n.md)。** コミュニティノード `n8n-nodes-proxy-workbench` です。
- **[Docker](docs/docker.md)。** サーバーや NAS で動く、チェッカー、API、ゲートウェイです。
- **[コマンドライン](docs/guide.md)。** Python パッケージでは `proxy-workbench --help`、Windows では、セットアップ中に PATH への追加を選んだ場合に `proxy-workbench-cli --help` が使えます。

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## 開発に参加する

初めての方は、[good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) から選んでください。どの課題にも、関係するファイルと、結果の確認方法が書かれています。質問やアイデアは、[Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) に英語かロシア語でお寄せください。手順は [CONTRIBUTING.md](CONTRIBUTING.ja.md) にあります。

協力してくださったすべての方に感謝します：

[![協力してくださった方々](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## ライセンス

[MIT](LICENSE)。Android アプリには、別のライセンス [GPL-3.0](native/android-vpn/LICENSE) が適用されます。

[変更履歴](CHANGELOG.md) · [今後の予定](docs/next.ja.md)
