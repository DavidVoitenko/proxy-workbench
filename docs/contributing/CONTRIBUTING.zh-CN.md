# 为 Proxy Workbench 做贡献

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · **简体中文**

感谢您的帮助。欢迎报告问题、提供新的公开代理来源、改进翻译和文档，也欢迎贡献代码。

只想把应用设置好？[Telegram 机器人](https://t.me/ProxyWorkbenchBot)会一步步带您完成。新闻和新版本发布在 [Telegram 频道](https://t.me/ProxyWorkbench)。

## 快速参与

**五分钟即可参与，无需写代码。** 您在 GitHub 上发布的内容是公开的，并会显示您的 GitHub 用户名。如果这可能给您带来风险，请不要发布。

- **[反馈在您的网络中是否可用](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)。** 只需选择四项。收集到的反馈会汇总成[适用情况](../readme/README.zh-CN.md#where-it-works)表。
- **[为想法投票](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)**，点击旁边的箭头即可，也可以提出您自己的想法。
- **[提交列表](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)**，分享可自动保持更新的免费代理或服务器列表。
- **[指出不自然的译文](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)**，帮助改进您所使用的语言。

**有更多时间**

- <b>报告问题：</b>使用[问题反馈表单](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml)，写明您的操作系统、应用版本以及预期结果。**使用说明**中的诊断信息会很有帮助。
- <b>改进翻译：</b>按照[单页翻译指南](../development/translating.md)操作。运行 `python packaging/locale_coverage.py --summary`，查看 12 个界面语言文件中哪些需要帮助。
- <b>认领任务：</b>查看带有 [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) 或 [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted) 标签的问题，也可以查看[路线图](https://github.com/DavidVoitenko/proxy-workbench/issues/17)。

凡是修改被合并的贡献者，其名字都会列在下个版本的发布说明中，并显示在项目首页上。如果您不希望被列出，请在 pull request 中说明。请阅读[行为准则](../../.github/CODE_OF_CONDUCT.md)。

## 您的第一个 pull request

1. 选择带有 [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) 标签的问题，并留言说明您开始处理了，以免别人重复开始。每个问题都会列出涉及的文件和检查结果的方法。
2. Fork 仓库，并按照[开发环境设置](#开发环境设置)操作。
3. 修改代码并运行问题中列出的测试，例如 `python -m unittest tests.project.test_feature_map`。提交 pull request 前，如果可以，请运行完整测试套件：`python packaging/run_tests.py`。
4. 提交 pull request，说明用户修改前后会看到什么，并注明问题编号（`Fixes #123`）。

欢迎在 issue 或 [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) 中提问。可以使用俄语或英语。

## 维护赞助链接

在当前仓库副本中，唯一配置的资助平台是 [GitHub Sponsors](../../.github/FUNDING.yml)。用户名与上游仓库所有者一致。发布之前，请确认所有者有公开且有效的 Sponsors 主页，并且仓库已启用赞助功能。如果链接跳转到普通用户主页，就不能说明该账号可以接收赞助。请按照 [GitHub 的赞助按钮说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository)操作。如果您维护的是 fork，请在启用赞助前核实收款人。Workbench 不处理付款、不展示推广返利内容，也不会更改贡献者需要通过的检查。

## 维护者指南：GitHub 页面

相关文件位于 `packaging/community`。运行 `python packaging/community/setup_github.py` 可将标签、Discussions 的开篇帖子以及新手任务与 GitHub 页面进行对比，不会修改任何内容。指定其中一部分并加上 `--apply` 参数，即可写入更改。每周一，**Where it works** 工作流会统计网络可用性反馈，并更新 README 中的表格和图片。带有 `invalid` 标签的反馈会被排除。发布说明会自动列出参与本次提交的贡献者。

## 保持指南更新

如果用户可见的行为发生变化，同一个 pull request 中也要更新相应文档。用户操作有变化时，请同时更新[英文手册](../program/manual.en.md)和[俄文手册](../program/manual.ru.md)。两个版本的章节标识要保持一致，这样切换语言时读者仍能留在原来的位置。新增功能时，请在[文档索引](../README.md)中链接到对应指南。标明需要开发版源码才能使用的功能。两个 README 中的安装说明要与实际发布版本一致。

## 保持模块职责单一

在仓库根目录运行 `python -I -B -S packaging/module_sizes.py`，列出手写源文件中最长的十个。要按建议的 2,000 行标准检查，请在同一命令后加上 `--limit 2000`。该工具统计受版本控制文件中的实际行数，不包括测试、清单文件、数据和六个[组装后的浏览器文件](../../frontend/README.md)。统计新文件前，先将文件加入暂存区。设置可选上限后，工具会列出所有超出该行数的文件；只要有文件超出，就会以状态码 1 退出。该检查不会阻止发布或合并。

按职责拆分大型模块。保留公开导入路径，并在拆分前后运行相同的行为测试。行为变化应单独提交，便于审查者比较两个版本。

## 把文件放到对应文件夹

[项目结构说明](../architecture.md)列出了各类文件应存放的文件夹。如果您的分支或 pull request 早于当前的目录调整，内容也不会丢失：先将 `main` 合并到您的分支，再运行 `python packaging/layout/move.py`，它会自动把您新增的文件移到对应文件夹，并修正导入、路径和链接。如果合并遇到困难，也可以保留 pull request 原状，由维护者使用 `packaging/layout/patch.py` 迁移。

## 开发环境设置

请使用 Python 3.11 或更新版本，并安装 Git。[API 指南](../automation/api.md)介绍了如何提交任务、查看进度和结果，以及如何重试。

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

在 Windows 上，请在 PowerShell 中运行 `.venv\Scripts\Activate.ps1` 激活环境。运行 `python -m proxy_workbench` 可打开桌面界面。

## 浏览器代码

请在 [frontend](../../frontend/README.md) 中修改 `index.html`、`style.css`、`app.js`、`personal.js`、`providers.js` 和 `vpn-preview.js` 的源文件。运行 `python -I -B -S frontend/build.py --write`，并一并提交更新后的源文件和生成文件。浏览器实际加载的文件也用于现有浏览器测试。其他脚本和另外十种语言包可直接在 `proxy_workbench/ui` 中修改。

## 验证

请在仓库根目录运行与 CI 相同的本地测试。测试使用合成输入、本地测试数据和临时数据库。

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

测试发现和运行期间，测试运行器会将 Python 的套接字和 DNS 请求限制在回环地址范围内。即使应用捕获了异常，任何外部请求尝试也会导致测试失败。继承运行器环境并加载 `sitecustomize` 的 Python 子进程也使用同样的限制。包括 Node 在内的其他可执行程序需要各自的本地测试数据。如果要在离线环境中验证整个进程树，请使用操作系统的网络隔离功能。

常规网关测试会提供模拟接口，并在监听器服务于回环地址时检查所请求的绑定地址。要在可信网络中检查真实的私有局域网接口，请单独运行 `python -m unittest tests.support.live_lan.LiveLanRecipeTests`。它会在所选接口上短暂开启一个经过身份验证的监听器；如果没有可用的私有接口，则会报告跳过测试。

如果修改控制 API，请同时更新对应路由和打包的 [OpenAPI 文档](../../proxy_workbench/openapi.json)。运行 `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run` 验证 API。可选的 API 长时间运行测试支持 macOS 和 Linux，运行命令为 `python -m tests.support.soak_api --seconds 900`。

## 您的贡献所适用的许可证

新贡献适用您所修改文件夹的许可证：`native/android-vpn` 中为 GPL-3.0-only，`integrations/n8n`、`integrations/home-assistant`、`examples/` 和 `integrations/` 中的集成方案为 MIT，其他所有文件夹均为 AGPL-3.0-only。

提交贡献即表示您也允许项目作者 (Davyd Voitenko) 在其他条款下发布该贡献。您保留版权以及在任何地方使用自己代码的权利。您无需签署任何文件。

- 请只提交您自己编写或有权转发的内容。如果包含他人代码，请注明作者、来源地址和许可证。
- 请勿将 `native/android-vpn` 中的代码复制到其他文件夹，否则会引入 GPL 许可证要求。反方向复制是可以的。
- 新增的第三方库可能会因“未知许可证”导致构建停止，[届时可按此说明处理](../program/licences.md#for-contributors)。

[英文版完整章节](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull request

- 每个 pull request 只包含一项修改，并为修改添加或更新测试。
- 说明用户在修改前后会看到什么。
- 在 [CHANGELOG.md](../../CHANGELOG.md) 的 **Unreleased** 下添加一行。
- CI 必须在 Linux、macOS 和 Windows 上全部通过。

## 安全

请通过 [GitHub 安全公告](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new)私下报告漏洞，不要在公开 issue 中报告。

## 负责任地使用

贡献内容应符合项目用途：工程实验、可用性基准测试和质量检查。请参阅[Privacy and responsible use](../privacy.md#before-your-first-check)（英文）。
