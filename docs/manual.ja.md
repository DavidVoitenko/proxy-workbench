---
layout: manual
lang: ja
title: "Proxy Workbench を使い始める"
description: "アプリのインストール、最初のリストのチェック、ローカルゲートウェイへの接続、使えるプロキシのエクスポートまでを説明する日本語の短縮ガイドです。"
back_to_top: "ページの先頭へ"
all_guides: "すべてのガイド"
---

# Proxy Workbench を使い始める

*日本語 · [英語版の完全なマニュアル](manual.en.md)。このページは短縮版です。内容が異なる場合は、英語版が正となります。*

[インストール](#install) · [初回チェック](#check) · [ゲートウェイ](#gateway) · [エクスポート](#export) · [トラブルシューティング](#help)

<a id="install"></a>

## Proxy Workbench をインストールする

> **これらのインストーラーは署名されていません。** SHA-256 を、同じファイルの信頼できる値と比較してください。一致しない場合や値を入手できない場合は、ファイルを開かないでください。[ダウンロード時の警告](download-warnings.ja.md)。チェックサムでは発行元を確認できません。

- **M シリーズチップ搭載の Mac（Apple Silicon）** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [インストーラー](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ポータブル版 ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [完全なソースアーカイブ](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

インストールの前にワークスペースをバックアップしてください。Windows 11 ARM64 では、ログイン時にトレイアイコンが表示されないことがあります。その場合は、**Alt+Tab** を押して Proxy Workbench のウィンドウを選択するか、アプリをもう一度起動してください。

**wheel をインストールする。** SHA-256 を確認したら、Python 3.11 以降の仮想環境を有効にします。ダウンロードフォルダーで次のコマンドを実行します。

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

Linux や、Python 3.11 以降、Git、pipx がインストールされたその他のコンピューターでは、タグ付きのソースをインストールして、デスクトップアプリを起動します。

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

インストール後に実行ファイルが見つからない場合は、`pipx ensurepath` を実行してから、新しいターミナルを開いてください。既存のソースチェックアウトでは、`Start.bat`、`Start.command`、`./run.sh` のいずれかを使用します。

<a id="check"></a>

## 初回チェック

1. 自分が管理する一覧を使用します。**ソース**で、パスワードのないアドレスを追加します。認証情報が必要なアカウントには、[ソースチェックアウト](personal.md)の**自分のプロキシ**を使用してください。
2. **スキャン**で、チェックを許可されている HTTPS ページを選びます。期待するステータスを選択してください。ページが HTTP 200 でエラーを返す可能性がある場合は、成功したレスポンスにだけ現れる短いテキストも必須条件に指定します。
3. チェックを開始します。**結果 → 有効**を開き、レスポンスを 1 つ展開します。サービスが期待どおりに応答したことを確認してください。接続に成功しただけでは不十分です。
4. 条件を満たしたプロキシをコピーするか、エクスポートします。一覧が短い場合は、チェックを増やす前に、失敗の内容と国のフィルターを確認してください。

![ステータスと遅延を表示した結果の表](assets/screenshots/results-dark.png)

認証情報を含まないローカルの一覧を CLI で使う場合は、ファイル名と URL を自分のものに置き換えてください。このコマンドは、専用のデータフォルダーを作成します。

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## アプリケーションを接続する

**ゲートウェイ**を開き、ローカルの待ち受けを開始して、表示されたアドレスをコピーします。そのアドレスを、アプリケーションのプロキシ設定に入力します。一般的な値は `http://127.0.0.1:8899` と `socks5h://127.0.0.1:8899` です。ポートは、アプリに表示されている実際のものを使用してください。アクセスを共有する明確な意図がない限り、LAN アクセスはオフのままにしてください。

そのアプリケーションから自分のページをテストします。ブラウザーが接続できない場合は、ゲートウェイに現在条件を満たしているプロキシが 1 つ以上あり、まだ動作していることを確認してください。待ち受けを停止したら、ブラウザーのプロキシ設定を元に戻します。機密性の高いトラフィックは、信頼できるエンドポイントだけを経由させてください。

<a id="export"></a>

## 結果をエクスポートする

**結果**で、まずフィルターを適用し、件数を確認します。1 行に 1 アドレスなら TXT、表形式なら CSV、ほかのプログラムで使うなら JSON を選びます。エクスポートしたファイルは、その時点のスナップショットです。古いファイルを使う前に、まだ有効かどうかを再度確認してください。認証情報、非公開の一覧、診断レポートは、公開の Issue に載せないでください。

新たにチェックせずに既存の測定結果を再度エクスポートするには、以前と同じディレクトリを使用します。

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## トラブルシューティング

### 速度を測定すると進捗が止まる

最初の実行では、速度測定用の URL を空欄にしてください。測定は、選択した少数のプロキシだけを対象に、自分が所有するファイルで行います。ソースチェックアウトでは、バイト数とダウンロードの合計時間の両方に上限を設定してください。たとえば `--speedtest-bytes 5000000 --speedtest-timeout 12` のように指定します。タイマーは、低速で途切れなく続く転送も含めて、ダウンロード全体に適用されます。[速度測定の制限](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### 有効な結果が表示されない

元の対象、期待するレスポンス、前回のチェック時刻、選択したプロファイルを確認してください。対象が 429 または 503 を返す場合は、指示された待機時間に従ってください。1 つのログインだけが失敗する場合は、アカウントとその有効期限を非公開の保存先で確認します。[エラーメッセージ](error-messages.md) · [詳細ガイド](guide.md)

英語のみのセクション：[ローカル API](manual.en.md#api) · [よくある質問](manual.en.md#faq) · [各セクションの詳細オプション](manual.en.md)
