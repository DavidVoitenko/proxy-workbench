# Proxy Workbench への参加方法

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · **日本語** · [简体中文](CONTRIBUTING.zh-CN.md)

ご協力ありがとうございます。不具合の報告、新しい公開プロキシの取得元の提案、翻訳、ドキュメント、コードの改善を歓迎します。

設定のお手伝いだけが必要な方へ。[Telegram ボット](https://t.me/ProxyWorkbenchBot)が手順を一つずつ案内します。お知らせや新バージョンは [Telegram チャンネル](https://t.me/ProxyWorkbench)で公開しています。

## すぐにできること

**コードを書かずに 5 分でできること。** GitHub に投稿した内容は公開され、GitHub のユーザー名が表示されます。それが不都合な場合は投稿しないでください。

- **[お使いのネットワークで使えるか知らせる](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)。** 4 つの選択肢を選ぶだけです。回答は[利用できる場所](../readme/README.ja.md#where-it-works)の表にまとめられます。
- **[アイデアに投票する](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)**。横の矢印を押すか、ご自身のアイデアを追加してください。
- **[リストを送る](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)**。自動で更新される無料プロキシやサーバーのリストを共有できます。
- **[不自然な表現を知らせる](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)**。お使いの言語で気になった言い回しを教えてください。

**もう少し時間がある場合**

- **不具合を報告する：** [報告フォーム](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml)を使い、OS、アプリのバージョン、期待していた動作を書いてください。**使い方**にある診断情報も役立ちます。
- **翻訳を改善する：** [1 ページの翻訳ガイド](../development/translating.md)に沿ってください。`python packaging/locale_coverage.py --summary` を実行すると、12 個の UI 翻訳のうち手助けが必要なものを確認できます。
- **作業に参加する：** [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) または [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted) のラベルが付いた issue、または[ロードマップ](https://github.com/DavidVoitenko/proxy-workbench/issues/17)から選んでください。

変更が取り込まれた方は全員、次のバージョンの説明文に名前が載り、トップページにも表示されます。希望しない場合はプルリクエストにその旨を書いてください。[行動規範](../../.github/CODE_OF_CONDUCT.md)もお読みください。

## 初めてのプルリクエスト

1. [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) のラベルが付いた issue を選び、ほかの人が同じ作業を始めないようコメントを残します。各 issue に、関係するファイルと確認方法が書かれています。
2. リポジトリをフォークし、[開発環境の準備](#開発環境の準備)に沿ってください。
3. 変更を加え、issue に記載されたテストを実行します。たとえば `python -m unittest tests.project.test_feature_map` です。プルリクエストを作る前に、可能であれば `python packaging/run_tests.py` で全テストを実行してください。
4. 変更前後でユーザーにどう見えるかを説明し、issue 番号（`Fixes #123`）を記載してプルリクエストを作成します。

質問は issue または [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) に書いてください。ロシア語か英語でお願いします。

## スポンサーリンクの管理

このチェックアウトで設定されている寄付プラットフォームは [GitHub Sponsors](../../.github/FUNDING.yml) のみです。ユーザー名は上流リポジトリの所有者と一致しています。公開前に、所有者の公開 Sponsors プロフィールが有効であり、リポジトリでスポンサー機能が有効になっていることを確認してください。通常のユーザープロフィールに転送されるだけでは、寄付を受け付けている証拠になりません。[GitHub のスポンサー表示ボタンの手順](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository)に従ってください。フォークを管理している場合は、スポンサーの受取人を確認してから有効にしてください。Workbench は支払いを処理せず、アフィリエイト広告を表示せず、貢献者が利用できる確認機能も変更しません。

## 管理者向け：GitHub のページ

関連ファイルは `packaging/community` にあります。`python packaging/community/setup_github.py` を実行すると、ラベル、Discussions の最初の投稿、初心者向けタスクを GitHub のページと比較できます（何も変更しません）。対象を 1 つ指定して `--apply` を付けると書き込まれます。毎週月曜日、**Where it works** ワークフローがネットワークの報告を集計し、README の表と画像を更新します。`invalid` ラベルが付いた報告は除外されます。リリースの説明文には、その変更に関わった人の名前が自動で入ります。

## ガイドを最新に保つ

ユーザーに見える動作を変更した場合は、同じプルリクエストで対応するドキュメントも更新します。ユーザーの操作が変わる場合は、[英語のマニュアル](../program/manual.en.md)と[ロシア語のマニュアル](../program/manual.ru.md)を一緒に更新してください。言語を切り替えても同じ場所を読めるように、両方でセクション ID をそろえます。新機能の個別ガイドへのリンクは[ドキュメント一覧](../README.md)に追加します。開発用チェックアウトが必要な機能には、そのことを明記してください。インストール手順は、両方の README で実際のリリースに合わせます。

## モジュールの役割を保つ

チェックアウトのルートで `python -I -B -S packaging/module_sizes.py` を実行すると、手書きのソースのうち長いものを 10 個表示できます。2,000 行の目安に照らして確認するには、同じコマンドに `--limit 2000` を付けてください。Git で管理されているファイルの物理行数を数えます。テスト、カタログ、データ、[組み立て済みのブラウザーファイル 6 個](../../frontend/README.md)は対象外です。数える前に新しいファイルをステージングしてください。任意の上限を指定すると、その行数を超えるファイルをすべて表示し、該当があれば終了コード 1 で終わります。リリースやマージを止めるものではありません。

大きなモジュールは役割ごとに分けます。公開インポートを引き続き使える状態にし、移動の前後で同じ動作テストを実行してください。動作の変更は分けて提出すると、2 つの版を比較しやすくなります。

## ファイルを正しいフォルダーに置く

[フォルダー構成の説明](../architecture.md)に、どのファイルをどこに置くかが書かれています。ブランチやプルリクエストがこの構成より古いものでも、内容が失われることはありません。`main` をブランチにマージしてから `python packaging/layout/move.py` を実行すると、新しいファイルが正しいフォルダーに移動され、インポート、パス、リンクも修正されます。マージが難しい場合はプルリクエストをそのまま残してください。こちらで `packaging/layout/patch.py` を使って移行します。

## 開発環境の準備

Python 3.11 以降と Git が必要です。[API ガイド](../automation/api.md)では、ジョブの送信、進捗、結果、再試行について説明しています。

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

Windows では、PowerShell で `.venv\Scripts\Activate.ps1` を実行して環境を有効にします。`python -m proxy_workbench` でデスクトップ画面を開きます。

## ブラウザーのコード

`index.html`、`style.css`、`app.js`、`personal.js`、`providers.js`、`vpn-preview.js` の元ファイルは [frontend](../../frontend/README.md) で編集します。`python -I -B -S frontend/build.py --write` を実行し、変更したソースと生成ファイルを一緒にコミットしてください。ブラウザーに配布するファイルは、変更していないブラウザーテストでも使われます。ほかのスクリプトと、残り 10 言語の UI 翻訳は `proxy_workbench/ui` で直接編集してください。

## 確認方法

リポジトリのルートから CI と同じローカルテストを実行します。テストではテスト用の仮データ、ローカルのテスト用ファイル、一時データベースを使います。

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

テストの検出と実行中、ランナーは Python のソケット通信と DNS 呼び出しをループバックに制限します。アプリが例外を処理した場合でも、外部への接続を試みると実行全体が失敗します。ランナーの環境を引き継いで `sitecustomize` を読み込む Python の子プロセスにも同じ制限が適用されます。Node などほかの実行ファイルには、それぞれローカルのテスト用データが必要です。プロセス全体をオフラインで確認する場合は、OS のネットワーク分離を使ってください。

通常のゲートウェイテストでは、模擬インターフェースを用意し、リスナーがループバックで動作している間に指定されたバインドアドレスを確認します。信頼できるネットワークで、実際のプライベート LAN インターフェースを確認するには、`python -m unittest tests.support.live_lan.LiveLanRecipeTests` を別に実行してください。選んだインターフェースで認証付きリスナーを短時間開き、利用できるプライベートインターフェースがなければスキップを報告します。

制御 API を変更する場合は、対応するルートと配布用の [OpenAPI ドキュメント](../../proxy_workbench/openapi.json)も一緒に更新します。API は `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run` で確認してください。任意の API 負荷テストは、macOS と Linux で `python -m tests.support.soak_api --seconds 900` を実行します。

## 貢献のライセンス

新しい貢献には、変更するフォルダーのライセンスが適用されます。`native/android-vpn` は GPL-3.0-only、`integrations/n8n`、`integrations/home-assistant`、`examples/` と `integrations/` 内の連携レシピは MIT、その他すべてのフォルダーは AGPL-3.0-only です。

貢献を送ることで、プロジェクト作者 (Davyd Voitenko) がそれをほかの条件でも公開することも許可します。著作権と、自分のコードをどこでも使う権利は保持されます。署名は必要ありません。

- 自分で書いたもの、または再配布の許可があるものだけを送ってください。ほかの人のコードを使う場合は、作者、入手先、ライセンスを明記してください。
- `native/android-vpn` のコードをほかのフォルダーにコピーしないでください。GPL が適用されてしまいます。逆方向は問題ありません。
- 新しいライブラリを追加すると、「不明なライセンス」としてビルドが止まることがあります。[その場合の対処法](../program/licences.md#for-contributors)

[英語のセクション全文](../../CONTRIBUTING.md#license-of-your-contribution)

## プルリクエスト

- 1 つのプルリクエストにつき変更は 1 つにし、テストを追加または更新してください。
- 変更前後でユーザーにどう見えるかを説明してください。
- [CHANGELOG.md](../../CHANGELOG.md) の **Unreleased** の下に 1 行追加してください。
- Linux、macOS、Windows の CI をすべて通してください。

## セキュリティ

脆弱性は公開 issue ではなく、[GitHub のセキュリティアドバイザリー](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new)から非公開で報告してください。

## 責任ある利用

貢献内容は、技術実験、接続の可用性の計測、品質確認というプロジェクトの目的に沿う必要があります。[Privacy and responsible use](../privacy.md#before-your-first-check)をご覧ください（英語）。
