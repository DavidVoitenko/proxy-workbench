# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · **Deutsch** · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Herunterladen](#333-herunterladen) · [Handbuch](docs/manual.en.md) · [Funktionsübersicht · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Planung](docs/next.md#en)

*Der Link „Handbuch“ führt zur englischen Anleitung.*

**Finden Sie kostenlose Proxys, die mit den Diensten funktionieren, die Sie brauchen.**

Sie brauchen keine eigene Liste: Proxy Workbench sammelt Adressen aus öffentlichen Quellen, sendet echte Anfragen an die von Ihnen gewählten Dienste und behält die Proxys, die die erwartete Antwort liefern. Sie sehen Antwortzeiten und warum Prüfungen fehlgeschlagen sind. Exportieren Sie die Treffer oder nutzen Sie sie über ein einziges lokales Gateway. Eigene Proxys lassen sich ebenfalls importieren.

**[Demo ausprobieren](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[3.3.3 herunterladen](#333-herunterladen)　·　[VPN auf Android einrichten](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Ergebnistabelle von Proxy Workbench mit Antwortzeit und Prüfergebnis für jeden Proxy" width="900"></a>

*Klicken Sie auf den Screenshot, um die Oberfläche mit Beispieldaten auszuprobieren.*

## 3.3.3 herunterladen

Die Downloads für Windows und Mac enthalten Python bereits. Sichern Sie vor einem Update Ihren Arbeitsbereich.

> **Die Versionen 3.3.3 für Mac und Windows haben keine Herausgebersignatur.** Vergleichen Sie vor dem Öffnen eines Downloads dessen SHA-256 mit dem Wert aus einer vertrauenswürdigen Quelle für dieselbe Version und denselben Dateinamen, und zwar alle 64 Zeichen. **Öffnen Sie die Datei nicht**, wenn die Prüfsumme fehlt oder abweicht oder eine Warnung bestehen bleibt. Eine übereinstimmende Prüfsumme bestätigt nicht die Identität des Herausgebers. [Was tun, wenn das System warnt](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>So prüfen Sie SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| System | Herunterladen |
| --- | --- |
| Windows x64 | [Installationsprogramm](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Portable Version (ZIP)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Einrichtung](docs/manual.en.md#install) |

[Alle Downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Quellcode](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Schnellstart

1. Beginnen Sie mit den öffentlichen Quellen, die unter **Quellen** bereits ausgewählt sind, oder fügen Sie eigene HTTP-, HTTPS-, SOCKS4- oder SOCKS5-Adressen hinzu. Speichern Sie passwortgeschützte Einträge unter **Meine Proxys**.
2. Legen Sie die Website und die erwartete Antwort fest und starten Sie eine Prüfung. Öffnen Sie eine Zeile unter **Ergebnisse → Aktuell**, um jeden Versuch zu sehen.
3. Exportieren Sie die Treffer oder starten Sie das [lokale Gateway](docs/manual.en.md#gateway) und tragen Sie dessen Adresse in Ihrer Anwendung ein.

## Was Sie damit tun können

- **Quellen finden und vergleichen.** Bei neuen Installationen sind 106 unterstützte öffentliche Quellen aktiviert. Fügen Sie eigene Listen hinzu, sehen Sie, welche Quellen eindeutige funktionierende Adressen liefern, und prüfen Sie, wie lange Ergebnisse brauchbar bleiben.
- **Für Ihren konkreten Zweck prüfen.** Prüfen Sie einen oder mehrere Dienste, die Sie testen dürfen. Legen Sie anhand von Status oder erwartetem Inhalt fest, was als Erfolg gilt, vergleichen Sie Antwortzeiten und Fehlerdetails und wiederholen Sie die Prüfung, damit die Ergebnisse aktuell bleiben. Ein Erfolg gilt nur für diesen Dienst und diese Prüfung.
- **Geprüfte Adressen einsetzen.** Filtern und exportieren Sie Treffer, nutzen Sie ein lokales HTTP-/SOCKS5-Gateway oder führen Sie die Prüfung mit Docker auf einem NAS aus. Für Integrationen gibt es eine lokale API, MCP und n8n. Workbench VPN für Android ist eine eigene App für Ihre eigenen Server; VPN-Server stellt sie nicht bereit.

## KI-Agenten, n8n und Skripte

- **MCP-Server für KI-Agenten.** 18 Werkzeuge: Status von Pool und Gateway, Fortschritt von Aufträgen und, mit Ihrer ausdrücklichen Zustimmung, eine private Prüfung oder ein genehmigter Lauf. Standardmäßig nur lesend, mit einem Anfragelimit pro Agent. Der Server verbindet sich nur mit einer Proxy-Workbench-Instanz, die auf `127.0.0.1` läuft.
  Client-Einrichtung, Werkzeuge und Grenzen: [MCP-Anleitung](docs/mcp-status.md)
- **Community-Nodes für n8n.** Installieren Sie `n8n-nodes-proxy-workbench` in Ihrem selbst gehosteten n8n (Settings → Community nodes): Gateway-Überwachung, Trigger, Prüfungen und Laufstatus. [n8n-Anleitung](docs/n8n.md)
- **Jede App und jedes Skript.** Tragen Sie das rotierende Gateway `127.0.0.1:8899` ein (HTTP und SOCKS5 auf einem Port) oder nutzen Sie die [lokale API](docs/api.md) und das [Docker-Image](docs/docker.md).

## Neu in 3.3.3

- **VPN für Android.** Wählen Sie Ihre eigenen Trojan/TLS-Server in der Desktop-App aus und übertragen Sie sie in einer Datei auf das Telefon. Die Liste wird standardmäßig verschlüsselt. [Workbench VPN einrichten](docs/personal-vpn-android.md)
- **Der Gateway-Port bleibt gleich.** Wechseln Sie unter Windows das Netzwerk, ohne die Proxy-Einstellungen in jeder App zu ändern.
- **Windows-Bedienung über Alt+Tab.** Fehlt unter Windows 11 ARM64 das Symbol im Infobereich, wechseln Sie zum Fenster von Proxy Workbench. Dort können Sie die Oberfläche öffnen, das Gateway starten oder pausieren oder das Programm beenden.

## Funktionsübersicht

Von 196 Punkten sind **129 geprüft** und **24 umgesetzt, aber noch nicht geprüft**. Klicken Sie auf eine Zahl, um die einzelnen Funktionen, die getesteten Umgebungen und die verbleibende Arbeit zu sehen. Die interaktive Übersicht ist auf Russisch.

| Bereich | [Geprüft](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Prüfung steht aus](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Begonnen](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Nicht begonnen](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Zurückgestellt](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Außerhalb des Projektumfangs](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Kernfunktionen](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Erweiterungen](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN und zugehörige Werkzeuge](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Alle 196 Punkte](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN und Geräte.** Workbench VPN für Android 10+ ARM64 benötigt Ihre eigenen Server. Es sind keine Server enthalten. Systemweite Tunnel auf dem Computer erfordern separate Dienste. [Persönliche Verbindungen](docs/vpn-personal.md) · [Geräteprofile](docs/vpn-devices.md) · [31 VPN-Punkte · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Mitmachen

Neu hier? Suchen Sie sich eine [Aufgabe für den Einstieg](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) aus. Jede nennt die betroffenen Dateien und beschreibt, wie Sie das Ergebnis prüfen. Fragen und Ideen sind in den [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) willkommen, auf Englisch oder Russisch. Die einzelnen Schritte stehen in [CONTRIBUTING.md](CONTRIBUTING.md).

Danke an alle, die geholfen haben:

[![Mitwirkende](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Alle Anleitungen](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Datenschutz](docs/privacy.md) · [Änderungsverlauf](CHANGELOG.md) · [Mitmachen](CONTRIBUTING.md) · [MIT](LICENSE)
