# 使用私有 Android VPN 节点池

*简体中文 · [英文原文](personal-vpn-android.md)。如内容有出入，以英文版为准。*

[Workbench VPN](../native/android-vpn/README.md) 是一款独立的 GPL-3.0 俄语 Android 客户端 (`org.proxyworkbench.vpn`)，用于连接您自己的 Trojan/TLS 服务器，支持 **arm64-v8a 架构的 Android 10 (API 29) 及更高版本**。

## 快速入门：传输到 Android 10+ (ARM64) 设备并运行

1. **准备服务器和手机。** 您需要自己的 Trojan/TLS 服务器（公网 IPv4、端口 1–65535、与 TLS 证书匹配的小写 DNS 名称，以及由 12–128 个 ASCII 字母、数字、连字符或下划线组成的密码）、一个您认可的公网 IPv4 DNS 解析器（您的服务器可通过 TCP 和 UDP 端口 53 访问），以及一部运行 Android 10 或更高版本的 arm64-v8a 手机。检查节点之前，请先在计算机上安装[固定版本的桌面版 Mihomo](vpn-distribution.md)。
2. **获取应用。** 下载[已签名的 APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) 及其 [SHA-256 校验和](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256)。验证校验和与构建证明，然后对照 `native/android-vpn/release/certificate.sha256` 检查 v2/v3 签名（请参阅 [Android APK 签名与验证](signing.md#sign-and-verify-the-android-apk)）。如需本地构建或测试，请使用[源码构建](../native/android-vpn/README.md#build-and-test)或[一次性测试 APK](../native/android-vpn/README.md#build-a-disposable-test-apk)。切勿将真实凭据导入一次性测试版本。
3. **从桌面版（或 CLI）导出并验证。** 在[桌面版](personal-nodes.md#send-approved-rows-to-workbench-vpn-for-android)中运行节点检查，选择 **Android 池**，并按导入顺序输入已通过检查的 Trojan 行号（例如 `2,1`）。**加密 Android 节点池 (pool.pwb)** 默认启用。确认所有权、凭据导出、保存加密文件以及更大的设备适用范围，输入两次密码短语，然后重新检查并下载 `pool.pwb`。在 CLI 中，请传入 `--encrypt-android-pool`（[通过 CLI 加密导出](personal-vpn-android.md#export-an-encrypted-pool)）。在桌面版中，明确取消勾选该复选框后，可以使用[明文 TXT](personal-vpn-android.md#export-a-plain-text-pool)。
4. **私密传输。** 通过私有的本地通道，仅将 `pool.pwb` 复制到手机。请将 16–128 个字符的传输密码短语与文件和服务器密码分开保管。导入后，手机使用自带的内嵌核心，无需连接桌面版。
5. **在手机上导入并检查。** 在未连接状态下，点按 **Открыть файл**（“打开文件”）或 **Заменить пул**（“替换节点池”），选择 `pool.pwb`，输入密码短语并点按 **Расшифровать**（“解密”）。如果意外出现 **Открытый TXT**（“明文 TXT”），请取消。核实每台服务器，输入您认可的 DNS 解析器的 IPv4，然后点按 **Подтверждаю**（“我确认”）。删除不再需要的传输文件和所有明文副本。您还可以选择运行 **Проверить пул без VPN**（“不启用 VPN 检查节点池”）→ **Проверить все**（“全部检查”），并通过 **Выбрать №…**（“选择第 … 号”）选择一个通过检查的行。
6. **连接并验证。** 根据需要选择可选的会话设置：**Если проверка DNS не пройдёт…**（“如果 DNS 检查未通过…”）、**Только на мобильной сети…**（“仅在移动网络下…”）或 **Только выбранные приложения на этот сеанс**（“本次会话仅限所选应用”），然后点按 **Подключить**（“连接”）并同意 Android 的 VPN 提示。等待通过所选服务器进行的 TCP DNS 检查成功。之后可以通过 **Переключить сервер**（“切换服务器”）→ **Перейти на №…**（“切换到第 … 号”）更换服务器。
7. **断开连接并移除数据。** 在应用或通知中点按 **Отключить**（“断开连接”），即可停止重试并恢复普通网络连接。如需清除加密的节点池及其 Android Keystore 密钥，请先断开连接，再点按 **Удалить пул**（“删除节点池”）。

**限制：**

- 导出的节点池包含服务器凭据，且不包含桌面版的目标限制：VPN 覆盖的应用可以通过您的服务器向任何目标发送流量。
- 不支持始终开启的 VPN 和设备级网络终止开关 (kill switch)。停止应用、撤销权限或强制终止应用，都可能恢复普通网络连接。
- 普通 DNS 请求在您的服务器与解析器之间通过端口 53 以未加密方式传输，其他应用也可能使用自己的 DNS。
- TCP DNS 检查通过，并不表示 UDP、IPv6、吞吐量或每个应用也已通过验证。
- 尚未在实体手机和蜂窝网络上进行测试（请参阅[验证范围](personal-vpn-android.md#verification-scope)）。

## 在手机上

1. 在未连接状态下，点按 **Открыть файл** 或 **Заменить пул** 并选择本地文件。对于 `pool.pwb`，请输入传输密码短语并点按 **Расшифровать**。如果您预期的是受保护的文件，而核对界面显示 **Открытый TXT**，请取消。检查每台服务器，并输入您认可的 DNS 解析器的公网 IPv4。该解析器必须接受来自您服务器的 TCP 和 UDP 端口 53 请求。点按 **Подтверждаю** 将替换已保存的整个节点池。如果密码短语错误、受保护的文件已损坏，或者您点按 **Отмена**（“取消”），已保存的节点池将保持不变。离开应用会关闭核对界面。导入不会启动 VPN 或服务器检查。手机使用 Android Keystore 密钥保存经确认的节点池。请删除不再需要的传输文件和明文副本。
2. 连接之前，您可以[编辑已保存的节点池](personal-vpn-android.md#edit-the-saved-pool)。手动选择服务器，或[先检查节点池](personal-vpn-android.md#check-the-pool-before-connecting)。如需允许在 DNS 检查失败后尝试已确认列表中的其余服务器，请在连接前选择 **Если проверка DNS не пройдёт…**。如需[在所有 Wi-Fi 网络上暂停](personal-vpn-android.md#pause-on-wi-fi)，还需选择 **Только на мобильной сети…**。默认情况下，VPN 覆盖手机上的其他应用。如需[选择特定应用](personal-vpn-android.md#choose-apps-for-one-session)，请在点按 **Подключить** 之前选择 **Только выбранные приложения на этот сеанс**。如果启用了此选项，请核对所选应用。如果出现 Android 的 VPN 提示，请予以同意。VPN 启动时以及之后每隔 15 分钟，手机会通过该服务器检查一次 DNS 应答。无需公共检查服务或代理监听器。
3. 如需[在不断开连接的情况下切换服务器](personal-vpn-android.md#switch-servers-without-disconnecting)，请选择另一行并点按 **Переключить сервер**，然后点按 **Перейти на №…**。手动检查只尝试一次。正常运行期间，自动恢复只会重试当前服务器，除非您已允许使用节点池中的其余服务器。获得允许后，DNS 检查失败时会依次尝试列表中的下一台服务器。如果全部失败，服务通常会等待 15 分钟再重试。
4. 如果默认网络消失，或者被 Android 阻止或挂起，VPN 会保留其路由并暂停流量。当该网络恢复或由另一个符合条件的网络接替时，应用会至少等待两秒，并再次检查 DNS，然后才恢复流量。这可能会提前结束 15 分钟的等待。网络反复变化时，每分钟最多触发一轮新的检查。您最初对备用服务器的选择仍然有效。
5. 在应用或通知中点按 **Отключить**，即可取消重试并恢复普通网络连接。之后即使网络恢复，VPN 也会保持关闭。如需清除加密的节点池及其密钥，请在未连接状态下点按 **Удалить пул**。

该应用通过 Android 的 [VpnService](https://developer.android.com/develop/connectivity/vpn) 为所覆盖的应用路由 IPv4 和 IPv6 流量，并将自身的 UID 排除在外，以便进行加密传输。

仅提供英文版的章节：[从 Workbench 导出](personal-vpn-android.md#export-from-workbench) · [为单次会话选择应用](personal-vpn-android.md#choose-apps-for-one-session) · [连接前检查节点池](personal-vpn-android.md#check-the-pool-before-connecting) · [通过 USB 使用移动代理](personal-vpn-android.md#mobile-proxy-over-usb) · [验证范围](personal-vpn-android.md#verification-scope)
