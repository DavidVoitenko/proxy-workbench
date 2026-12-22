# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · **日本語** <!-- 简体中文: README.zh-CN.md -->

[ダウンロード](#333-をダウンロード) · [ユーザーガイド](docs/manual.en.md) · [機能マップ · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [今後の予定](docs/next.md#en)

*上のマニュアルへのリンクは英語版を開きます。*

**使いたいサービスで実際に動く無料プロキシを見つけましょう。**

リストを用意する必要はありません。Proxy Workbench は公開ソースからアドレスを集め、選んだサービスに実際のリクエストを送り、期待どおりの応答を返したプロキシだけを残します。応答時間と、チェックに失敗した理由も確認できます。条件に合ったアドレスはエクスポートするか、1 つのローカルゲートウェイ経由で利用できます。自分のプロキシをインポートすることもできます。

**[デモを試す](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[3.3.3 をダウンロード](#333-をダウンロード)　·　[Android で VPN を設定](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="各プロキシの応答時間とチェック結果を表示する Proxy Workbench の結果テーブル" width="900"></a>

*スクリーンショットをクリックすると、サンプルデータで画面を試せます。*

## 3.3.3 をダウンロード

Windows 版と Mac 版には Python が含まれています。更新する前にワークスペースをバックアップしてください。

> **Mac 版と Windows 版の 3.3.3 には発行元の署名がありません。** ダウンロードしたファイルを開く前に、その SHA-256 を、信頼できる情報源にある同じリリース・同じファイル名の値と 64 文字すべて照合してください。チェックサムが見つからない場合、一致しない場合、または警告が消えない場合は、**ファイルを開かないでください**。チェックサムが一致しても、発行元が確認されたことにはなりません。[システムの警告が表示されたときの対処](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>SHA-256 の確認方法</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| システム | ダウンロード |
| --- | --- |
| Windows x64 | [インストーラー](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ポータブル版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [セットアップ](docs/manual.en.md#install) |

[すべてのファイル](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [ソースコード](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## クイックスタート

1. **ソース**で最初から選択されている公開ソースを使うか、自分の HTTP、HTTPS、SOCKS4、SOCKS5 アドレスを追加します。パスワード付きのプロキシは**自分のプロキシ**に保存してください。
2. サイトと期待する応答を設定し、チェックを開始します。**結果 → 有効**で行を開くと、試行ごとの結果を確認できます。
3. 条件に合ったアドレスをエクスポートするか、[ローカルゲートウェイ](docs/manual.en.md#gateway)を起動して、そのアドレスをアプリに入力します。

## できること

- **ソースを見つけて比較。** 新規インストールでは、対応する 106 の公開ソースが有効になっています。自分のリストを追加し、どのソースからほかにはない動作中のアドレスが得られるか、結果がどのくらいの間使えるかを確認できます。
- **実際の用途に合わせてチェック。** テストを許可されているサービスを 1 つ以上チェックします。成功の条件をステータスまたは期待する内容で決め、応答時間と失敗の詳細を比較し、再チェックで結果を新しく保ちます。合格という結果は、そのサービスとそのチェックにだけ当てはまります。
- **確認済みのアドレスを活用。** 結果を絞り込んでエクスポートしたり、ローカルの HTTP/SOCKS5 ゲートウェイを使ったり、Docker を使って NAS でチェックを実行したりできます。連携にはローカル API、MCP、n8n を利用できます。Android 用の Workbench VPN は、自分のサーバーに接続するための別アプリです。VPN サーバーは提供しません。

## AI エージェント、n8n、スクリプトから使う

- **AI エージェント用の MCP サーバー。** 18 のツールで、プールとゲートウェイの状態やジョブの進行状況を確認できます。明示的に許可した場合は、非公開のチェック、または承認された実行を 1 回だけ行うこともできます。既定では読み取り専用で、エージェントごとにリクエスト数の上限があります。通信先は `127.0.0.1` で動作中の Proxy Workbench だけです。
  クライアントの設定、ツール、制限: [MCP ガイド](docs/mcp-status.md)
- **n8n のコミュニティノード。** セルフホストの n8n に `n8n-nodes-proxy-workbench` をインストールします（Settings → Community nodes）。ゲートウェイの監視、トリガー、チェック、実行状況の確認ができます。[n8n ガイド](docs/n8n.md)
- **あらゆるアプリやスクリプト。** ローテーションゲートウェイ `127.0.0.1:8899`（1 つのポートで HTTP と SOCKS5 に対応）を指定するか、[ローカル API](docs/api.md) や [Docker イメージ](docs/docker.md)を使います。

## 3.3.3 の新機能

- **Android 用 VPN。** デスクトップアプリで自分の Trojan/TLS サーバーを選び、1 つのファイルでスマートフォンに移せます。リストは既定で暗号化されます。[Workbench VPN を設定する](docs/personal-vpn-android.md)
- **ゲートウェイのポートはそのまま。** Windows でネットワークを切り替えても、各アプリのプロキシ設定を変更する必要はありません。
- **Windows では Alt+Tab で操作。** Windows 11 ARM64 で通知領域にアイコンが表示されない場合は、Proxy Workbench のウィンドウに切り替えてください。画面を開く、ゲートウェイを開始または一時停止する、終了するといった操作ができます。

## 機能マップ

196 項目のうち、**129 項目は検証済み**、**24 項目は実装済みで検証待ち**です。数字をクリックすると、該当する機能、テストした環境、残りの作業を確認できます。インタラクティブマップはロシア語です。

| 分野 | [検証済み](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [検証待ち](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [着手済み](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [未着手](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [延期](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [対象外](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [主要機能](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [拡張機能](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN と関連ツール](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[全 196 項目](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN とデバイス。** Android 10+ ARM64 用の Workbench VPN を使うには、自分のサーバーが必要です。サーバーは付属していません。パソコンでシステム全体のトンネルを使うには、別のサービスが必要です。[個人用の接続](docs/vpn-personal.md) · [デバイスプロファイル](docs/vpn-devices.md) · [VPN の 31 項目 · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## 開発に参加する

初めての方は、[初心者向けの課題](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)から選んでください。それぞれに、関係するファイルと結果の確認方法が書かれています。質問やアイデアは [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) に英語またはロシア語でお寄せください。手順は [CONTRIBUTING.md](CONTRIBUTING.md) にあります。

協力してくださった皆さん、ありがとうございます。

[![貢献者](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[すべてのガイド](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [プライバシー](docs/privacy.md) · [変更履歴](CHANGELOG.md) · [開発に参加する](CONTRIBUTING.md) · [MIT](LICENSE)
