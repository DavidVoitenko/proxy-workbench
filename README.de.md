<!-- Generated. Edit packaging/readme/de.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Eine kostenlose App für zwei Aufgaben: Webseiten öffnen, die bei Ihnen gesperrt sind, und Proxys finden, die wirklich funktionieren.** Sie läuft auf Ihrem Computer, sucht einen Server oder Proxy, der antwortet, und leitet Ihren Browser und andere Programme darüber. Open Source, kein Konto nötig.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · **Deutsch** · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Gesperrte Webseiten öffnen

Nachrichtenseiten, Messenger oder andere Dienste öffnen sich in Ihrem Netz nicht.

**1.** Fügen Sie unter **Offenes Internet** einen Schlüssel ein und klicken Sie auf **Schlüssel hinzufügen**. Ein Schlüssel ist eine Zeile wie `vless://…` von einem VPN-Dienst, von Bekannten oder von Ihrem eigenen Server.

**2.** Klicken Sie auf **Verbinden** (beim ersten Mal **Laden und verbinden**) und warten Sie, bis **Verbunden** erscheint.

**3.** Kein Schlüssel? Klicken Sie auf **Ich habe keinen Schlüssel** und wählen Sie einen anderen Weg.

**[Herunterladen →](#download)**

</td>

<td width="50%" valign="top">

### Funktionierende Proxys finden

Ein Proxy gibt Ihre Anfragen unter einer anderen Adresse an eine Website weiter. Für Tests, Skripte und Server zu Hause.

**1.** Öffnen Sie **Scan → Schnellstart** und wählen Sie, wofür Sie die Proxys brauchen, oder geben Sie eine Website ein, die Sie testen dürfen.

**2.** Klicken Sie auf **Finden und prüfen**. Die App testet Adressen aus öffentlichen Listen, höchstens drei Minuten lang.

**3.** Klicken Sie auf **Kopieren** oder tragen Sie in Ihrem Programm eine einzige Adresse aus **Rotierendes Gateway** ein.

**[Demo ausprobieren →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[4.0.0 herunterladen](#download)** · [Benutzerhandbuch](docs/manual.en.md) · [Alle Anleitungen](docs/README.md) · [Website](https://davidvoitenko.github.io/proxy-workbench/)

## Was die App kann

### Gesperrte Webseiten öffnen

- **[Schlüssel und Abos](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. Die App nimmt den schnellsten Schlüssel und wechselt, wenn einer ausfällt.
- **Sie wählen die Webseiten.** Sie entscheiden, was über den Schlüssel läuft: alles, nur die Webseiten auf Ihrer Liste oder alles außer diesen, zum Beispiel alles außer Ihrer Bank.
- **[Kein Schlüssel](docs/start/no-key.md).** Öffnen Sie manche Webseiten direkt, holen Sie die Nachrichten in [Telegram](docs/start/telegram.md) zurück oder nutzen Sie Cloudflare WARP, öffentliche Server oder Tor (wenn der Tor Browser installiert ist).
- **[Warum sich eine Website nicht öffnet](docs/start/site-does-not-open.md).** Der wahrscheinliche Grund und was helfen kann, auch dort, wo sich [nur erlaubte Webseiten öffnen](docs/start/allowed-sites-only.md).
- **[Ihr eigener Server](docs/start/own-server.md).** Mieten Sie einen mit Debian oder Ubuntu. Die App zeigt jede Änderung und richtet ihn dann ein.
- **Handy und Familie.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [die App auf einem USB-Stick](docs/start/without-internet.md) und [Ihr Internet für Angehörige](docs/start/help-relatives.md), wenn Ihr Internetanbieter Verbindungen von außen zu Ihnen zulässt.
- **[Es funktioniert nicht?](docs/start/it-does-not-work.md)** Suchen Sie Ihre Meldung und lesen Sie, worauf Sie klicken müssen.

### Funktionierende Proxys finden

- **[Sammeln](docs/start/find-free-proxies.md).** 112 öffentliche Listen sind von Anfang an eingeschaltet. Fügen Sie [Ihre eigene Liste](docs/start/check-my-list.md) und bezahlte Proxys hinzu.
- **Prüfen.** Antwortzeit, Land und der Grund für jeden Fehlschlag, ermittelt mit echten Anfragen an Webseiten, die Sie testen dürfen. Auch nach Zeitplan, auf einem Computer oder NAS.
- **[Nutzen](docs/start/one-address.md).** Eine Adresse, `127.0.0.1:8899`, nimmt HTTP und SOCKS5 an und wechselt die Proxys für Sie. Export als TXT, CSV oder JSON.
- **[Automatisieren](docs/start/api-mcp-n8n.md).** Skripte, KI-Agenten und n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Ergebnistabelle von Proxy Workbench mit Antwortzeit und Prüfergebnis für jeden Proxy" width="900"></a>

*Ergebnisse einer Proxy-Prüfung. Klicken Sie auf den Screenshot, um die Oberfläche mit Beispieldaten auszuprobieren.*

<a id="download"></a>

## 4.0.0 herunterladen

Unter Windows und auf dem Mac müssen Sie sonst nichts installieren. Wenn Sie sich zum ersten Mal verbinden, um gesperrte Webseiten zu öffnen, lädt die App eine Komponente von GitHub, etwa 20 MB. Sie aktualisieren? [Speichern Sie zuerst eine Kopie Ihrer Daten](docs/storage.md#copy-a-workspace-in-desktop).

> **Die Dateien von 4.0.0 für Mac und Windows haben keine Signatur des Herausgebers.** Windows und macOS werden Sie deshalb warnen. Prüfen Sie zuerst, ob jemand die Datei ausgetauscht hat: Der SHA-256-Wert der Datei, ein Fingerabdruck aus 64 Zeichen, muss mit ihrer Zeile in [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) übereinstimmen. **Öffnen Sie die Datei nicht**, wenn die Prüfsumme fehlt oder abweicht. Eine übereinstimmende Prüfsumme bestätigt den Herausgeber nicht. [Was Sie tun können, wenn Ihr System warnt](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>So prüfen Sie SHA-256</summary>

Schreiben Sie den Namen der Datei an die Stelle von `FILE`.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Nehmen Sie die erste Datei in Ihrer Zeile. Den Chip oder Prozessor nennt Ihnen **Über diesen Mac** im Apple-Menü.

| System | Herunterladen |
| --- | --- |
| Windows (x64, fast jeder PC) | [Installationsprogramm](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Portable Version (ZIP)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, Apple-Chip (M1 und neuer) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, Intel-Prozessor | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, die meisten Handys) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Einrichtung](docs/manual.en.md#install) |

[Alle Downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Quellcode](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Was die App nicht verspricht

- Kein Weg funktioniert in jedem Netz. Wo sich nur erlaubte Webseiten öffnen, hängt es von der Adresse des Servers, der Region und dem Netzbetreiber ab.
- Das Projekt betreibt keine Server und verkauft keine Schlüssel. Öffentliche Server und kostenlose Proxys werden von Fremden betrieben: Geben Sie darüber niemals Passwörter ein und öffnen Sie darüber niemals die Seite Ihrer Bank.
- Das ist keine Anonymität. Der Betreiber eines Servers sieht, welche Webseiten Sie besuchen, und die Firma, die den Server vermietet, weiß meist, wer ihn mietet.
- Eine bestandene Prüfung gilt für diese Website in diesem Moment.
- Gesetze zu VPNs und gesperrten Webseiten sind von Land zu Land verschieden und ändern sich. Informieren Sie sich zuerst, was für Sie gilt.
- Nicht alles wurde in echten Netzen getestet, und die Android-App noch nie auf echten Handys. Bisherige Ergebnisse, auf Russisch: [Proxys](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Datenschutz

Kein Konto, keine Auswertung der Nutzung, keine automatischen Absturzberichte. Schlüssel und Ergebnisse bleiben auf Ihrem Computer.<br>
Die Webseiten, Server und Proxys, mit denen Sie sich verbinden, sehen Ihre Anfragen. [Mehr dazu](docs/privacy.md)

## Für Entwickler

- **[API](docs/api.md).** Prüfungen starten und Ergebnisse lesen, über lokales HTTP.
- **[MCP](docs/mcp-status.md).** Ein lokaler Server für KI-Agenten, standardmäßig nur mit Lesezugriff.
- **[n8n](docs/n8n.md).** Community-Nodes `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Proxy-Prüfung, API und Gateway für einen Server oder NAS.
- **[Kommandozeile](docs/guide.md).** `proxy-workbench --help` aus dem Python-Paket, `proxy-workbench-cli --help` unter Windows, wenn Sie es bei der Installation zu PATH hinzufügen.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Mitmachen

Neu hier? Suchen Sie sich eine [Aufgabe für den Einstieg](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) aus. Bei jeder steht, um welche Dateien es geht und wie Sie das Ergebnis prüfen. Fragen und Ideen sind in den [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) willkommen, auf Englisch oder Russisch. Die einzelnen Schritte stehen in [CONTRIBUTING.md](CONTRIBUTING.de.md).

Danke an alle, die geholfen haben:

[![Mitwirkende](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Lizenz

[MIT](LICENSE). Die Android-App hat eine eigene Lizenz, [GPL-3.0](native/android-vpn/LICENSE).

[Änderungen](CHANGELOG.md) · [Pläne](docs/next.de.md)
