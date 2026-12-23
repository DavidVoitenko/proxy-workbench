# Code signing policy

This policy covers the Windows programs that the Proxy Workbench project
publishes on its [releases page](https://github.com/DavidVoitenko/proxy-workbench/releases).

**Status on 22 December 2026: no release is signed yet.** The project has not
been accepted by SignPath Foundation, and every Windows download up to and
including 4.0.0 has no publisher signature. The rules below apply from the first signed
release. Until then, [compare SHA-256 and the build origin](signing.md#verify-a-download)
before you open a file.

Signed releases use this service:

> Free code signing provided by [SignPath.io](https://about.signpath.io),
> certificate by [SignPath Foundation](https://signpath.org)

Windows then shows **SignPath Foundation** as the publisher. The certificate
belongs to the Foundation. The code belongs to this project.

## Team roles

| Role | Members | What they do |
| --- | --- | --- |
| Committers and reviewers | [DavidVoitenko](https://github.com/DavidVoitenko), owner of the repository | Change the source code and review every change proposed by anyone else before it is merged |
| Approvers | [DavidVoitenko](https://github.com/DavidVoitenko) | Decide whether a release may be signed and approve each signing request by hand |

Every member must use multi-factor authentication for GitHub and for
SignPath. A new member is added to this table before the role takes effect.

## What is signed

- `proxy-workbench-gui.exe` and `proxy-workbench-cli.exe`
- `proxy-workbench-<version>-windows-x64-setup.exe`, built from those two signed programs

The portable ZIP and the portable kit contain the same two signed programs. A
ZIP file cannot carry a publisher signature of its own.

Only programs built from this repository are signed. All signed files name the
product `Proxy Workbench` and the version of the release tag, and the signing
service rejects any other value. The programs include unsigned open-source
components, mainly Python and the libraries in
[requirements.txt](../../requirements.txt).

The installer and both ZIPs also carry the network component Mihomo as a
separate file: the unmodified release archive of
[its own project](vpn-distribution.md#inside-the-desktop-downloads), under its
own name, with its GPL-3.0 licence and the address of its source. This project
neither builds nor signs it. The build and the application compare it with the
SHA-256 in [vpn-cores.json](../../proxy_workbench/vpn-cores.json).

The macOS, Android and Linux files are outside this policy. See
[release checks and platform signing](signing.md).

## How a release is signed

1. The owner pushes a release tag. A tag pushed by anyone else, a manual run
   and a rerun started by someone else cannot reach the signing service.
2. GitHub-hosted runners run the tests and build the programs from the tagged
   commit with the public [release workflow](../../.github/workflows/release.yml).
3. SignPath checks that the files come from that repository, commit and
   workflow. An approver reviews the request and approves it by hand, first
   for the two programs and then for the installer.
4. The workflow compares each returned file with the one it submitted. Only
   the signature may differ. It also checks the publisher and the timestamp.
5. If any step fails, the Windows files are not published. There is no
   unsigned replacement.

The signing key never reaches the project, its runners or its maintainers.

## Privacy

This program sends no usage analytics and no crash reports. By itself it asks
GitHub once a day for a new version and downloads it. You can turn this off with
**Auto-update** behind the gear. If you have allowed free servers of other
people, it also reads the public lists once a day and checks which servers for
restricted networks are alive.

Checking proxies, opening a tunnel or updating a list contacts the servers
that the user selects. Their operators may keep logs. The
[privacy policy](../privacy.md) lists these connections and says how to turn off
the optional ones. For GitHub its [privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement)
applies.

## Changes to the system and removal

The installer works for the current user and needs no administrator rights. It
adds the programs, Start menu entries and an uninstaller. A desktop shortcut
and a `PATH` entry are added only when selected. Features that change network
settings, such as the [system proxy](../gateway/system-proxy.md), ask first and can be
turned off again.

To remove the program, open **Settings → Apps → Installed apps**, choose
**Proxy Workbench** and select **Uninstall**. For a portable copy, quit the
program and delete its folder. If the computer lost power during a connection,
the system may still use the proxy of the program. Since 4.0.0 the uninstaller
gives your own proxy and DNS settings back, takes out the start with Windows
and closes the access you gave to others. In a portable copy open
[Remove everything from this computer](../program/uninstall.md#remove-everything-from-this-computer)
before you delete the folder.

Uninstalling also takes the program folder out of the `Path` variable of your
user account. In 3.3.3 and older that entry stays and can be deleted by hand.
The uninstaller asks whether to delete your servers, saved passwords, settings
and results in `%LOCALAPPDATA%\proxy-workbench` too. They are kept unless you
answer **Yes**, and a silent removal always keeps them.

## Network features

The program tests proxies and VPN connections that the user supplies and can
send the user's own traffic through them. This includes ways to reach sites
that a network or a state blocks. It does not look for vulnerabilities in
other systems and does not turn off protection on the user's computer.
SignPath Foundation decides whether the project meets its
[conditions](https://signpath.org/terms).

## Report a problem

If a signed file behaves unexpectedly or differs from this policy, do not run
it. [Open an issue](https://github.com/DavidVoitenko/proxy-workbench/issues)
with the file name, version and SHA-256, without the file itself. You can also
report a violation to SignPath Foundation at
[support@signpath.io](mailto:support@signpath.io).
