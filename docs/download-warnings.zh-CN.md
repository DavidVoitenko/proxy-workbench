# 系统对下载文件发出警告时怎么办

*简体中文 · [英文原文](download-warnings.md#if-your-system-warns-about-a-download)。如内容有出入，以英文版为准。*

**请立即停止，不要打开该文件。** 保持安全防护功能开启。如果系统已隔离或删除该文件，请维持这一处理结果。记录警报名称、文件名、版本和发布页链接。仅凭出现警告这一点，并不能认定是误报。

3.3.3、3.3.2、3.3.1、3.3.0、3.2.0 和 3.1.0 的安装程序均没有发布者签名。对于 3.2.0，请使用[涵盖全部 12 个文件的单独清单](checksums-v3.2.0.txt)，其中包括 `SHA256SUMS`。[验证命令](signing.md#release-320)可离线运行。如需手动检查，请从可信来源获取相同版本和架构对应的 SHA-256。对于附带校验和的版本，请查找与 Windows 文件名一致并附加 `.sha256` 后缀的文件，或在 `SHA256SUMS-macos-arm64` 或 `SHA256SUMS-macos-x86_64` 中查找完全一致的磁盘映像名称。如果没有匹配的条目，请不要打开该文件。

在下载文件夹中，将 `FILE` 替换为准确的文件名，然后运行适用于您系统的命令。逐一比对全部 64 个字符，忽略大小写。

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- macOS 终端 · `shasum -a 256 'FILE'`

请核对[项目发布页面](https://github.com/DavidVoitenko/proxy-workbench/releases)、版本、平台和架构。对于已签名的文件，请在数字签名详细信息中核对发布者。如果该版本提供构建证明，请对照预期的仓库和提交[验证构建来源](signing.md#verify-the-build-origin)。

如果摘要不一致、来源无法确定或警告仍然存在，请停止安装。将警告文本和版本详情告知您的安全团队。不要对外泄露该文件、个人信息和密钥。

## 通过 GitHub 检查发布版本

3.1.0 和 3.2.0 版本缺少整套证明。对于带有证明和统一 `SHA256SUMS` 的版本，请将该文件与所需的发布文件一并下载。请使用另行获取且可信的 Proxy Workbench 安装（须支持 `verify-release`），以及已登录的 GitHub CLI（`gh`）。将 `vVERSION` 替换为准确的标签，将 `FILE` 替换为下载文件的路径。如需完整检查，请使用专用目录 `DIR`，并放入所有附件，包括清单文件和校验和列表。不要包含 GitHub 自动生成的两个“Source code”链接。

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

该命令使用 `gh` 查询标签和发布文件的元数据，并按摘要查询证明。文件内容始终留在本地。如需锁定到特定提交，请添加 `--commit`，后接经独立审查的提交的全部 40 个字符。检查成功表明所检查的字节来自本项目的发布工作流。[请另行检查发布者签名](signing.md)。出现任何失败都应停止，包括可能由手动重新上传导致的失败。3.1.0 版本没有此类证明。

## 离线 SHA-256 检查

对于 3.1.0，请使用[完整清单](checksums-v3.1.0.txt)，并按照[单个文件或完整文件夹的说明](signing.md#release-310)操作。该清单是在版本发布之后编制的，不提供发布者签名或构建证明。

如需自动比对，请使用另行获取且可信的项目检出副本，以及 Python 3.11 或更高版本。在项目根目录运行命令，并将示例中包含 `VERSION` 的文件名替换为实际名称。

对于单个下载文件，请将与之匹配的 `.sha256` 文件放在同一位置。也可以将统一的 `SHA256SUMS` 或对应 macOS 架构的校验和列表作为第二个参数传入。

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

该检查工具只读取本地文件，不会运行下载的文件，也不会发送数据。它要求文件名有且仅有一个完全匹配的条目，并区分大小写。退出码 0 表示校验和匹配，1 表示不匹配或检查未完成，2 表示命令语法无效。

**SHA-256 匹配并不能证明文件安全，也不能证明作者身份。** 如果攻击者同时替换了文件和校验和，两者同样会匹配。该结果在任何情况下都不表示可以放心运行该文件。

仅提供英文版的章节：[JSON 和校验和格式](download-warnings.md#json-and-checksum-format) · [发布前的报告审查（面向维护者）](download-warnings.md#review-existing-reports-before-a-release)
