<!-- Generated. Edit packaging/readme/de.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Ein offenes Gartentor mit einem hellen Weg zu einem leuchtenden Globus, dazu ein Laptop und ein Telefon mit großem rundem Einschaltknopf" width="100%"></picture>

# Proxy Workbench

**Kostenloses VPN und kostenlose Proxys in einer App. Ein Knopf, kein Konto.**

Klicken Sie auf **Verbinden**: Die App sucht selbst einen Weg, über den gesperrte Webseiten aufgehen, und verbindet Sie.

<a href="#download"><img src="docs/assets/readme/download.de.svg" alt="Herunterladen" height="56"></a>

Windows · macOS · Linux · Android · iPhone mit einer App aus dem App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=Version&amp;color=0f9d6b" alt="Version" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=Downloads&amp;color=0f9d6b" alt="Downloads" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=Lizenz&amp;message=MIT&amp;color=0f9d6b" alt="Lizenz" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <b>Deutsch</b> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## 4.0.0 herunterladen

Nehmen Sie die erste Datei in Ihrer Zeile. Unter Windows und Mac müssen Sie nichts weiter installieren. Beim ersten Verbinden lädt die App selbst noch einen Teil von GitHub herunter, etwa 20 MB.

<details>
<summary>Warnt Windows oder macOS vor der Datei? So prüfen und öffnen Sie sie</summary>

Die Version 4.0.0 für Mac und Windows hat keine Signatur des Herausgebers. Deshalb warnt das System. Prüfen Sie zuerst, ob die Datei unverändert ist: Ihr SHA-256-Fingerabdruck aus 64 Zeichen muss mit dem Eintrag in [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) übereinstimmen. **Öffnen Sie die Datei nicht**, wenn die Prüfsumme fehlt oder abweicht. Eine übereinstimmende Prüfsumme bestätigt den Herausgeber nicht.

Setzen Sie hier den Dateinamen statt `FILE` ein:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Was Sie bei einer Systemwarnung Schritt für Schritt tun können](docs/download-warnings.md#if-your-system-warns-about-a-download). Welchen Mac haben Sie? **Über diesen Mac** im Apple-Menü zeigt den Chip oder Prozessor an. Aktualisieren Sie die App? [Speichern Sie zuerst eine Kopie Ihrer Daten](docs/storage.md#move-to-another-computer): Beenden Sie die App und kopieren Sie den gesamten Datenordner selbst. Die eingebaute Kopie enthält Ihre VPN-Links, eigenen Server und gespeicherten Proxys nicht.

</details>

| System | Herunterladen |
| --- | --- |
| **Windows** (x64, fast jeder PC) | [Installationsprogramm](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Portable Version (ZIP)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, Apple-Chip (M1 und neuer) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, Intel-Prozessor | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 oder neuer (ARM64, die meisten Telefone) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Drei Verbindungswege, ohne unsere App](docs/start/phone-iphone.de.md) |
| Jedes System mit Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Einrichtung](docs/manual.en.md#install) |

[Alle Downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Quellcode](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Öffnet sich GitHub bei jemandem nicht? [Geben Sie die App ohne Internet weiter](docs/start/without-internet.de.md).

<p align="center"><a href="docs/start/connect.de.md"><img src="docs/assets/screenshots/open/connected.webp" alt="Die Seite Internet: verbunden, mit Land und großem rundem Knopf" width="76%"></a> <a href="docs/start/phone-android.de.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN auf einem Telefon: verbunden, Land und Geschwindigkeit" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Gesperrte Webseiten öffnen

Ein kostenloses VPN für Ihren Computer und Ihr Telefon.

**1.** Öffnen Sie die App und wählen Sie **Internet**.

**2.** Klicken Sie auf **Verbinden**. Die App fragt einmal, ob sie kostenlose Server von anderen Menschen nutzen darf.

**3.** Warten Sie auf **Sie sind verbunden** oder **Eingeschaltet, ohne Server** und rufen Sie die Website auf.

**[So verbinden Sie sich Schritt für Schritt →](docs/start/connect.de.md)**

</td>

<td width="50%" valign="top">

### Funktionierende Proxys finden

Kostenlose Adressen für Tests, Skripte und Programme.

**1.** Wählen Sie **Prüfen** und geben Sie eine Website ein, die Sie prüfen möchten, oder lassen Sie das Feld leer.

**2.** Klicken Sie auf **Suchen**. Die App behält nur Proxys, über die sich die Website tatsächlich öffnen lässt.

**3.** Klicken Sie auf **Kopieren** oder geben Sie Ihrem Programm eine Adresse, über die die App die Proxys selbst wechselt.

**[So finden Sie Schritt für Schritt Proxys →](docs/start/find-free-proxies.de.md)**

</td>

</tr>
</table>

## Kostenlos oder mit eigenem Proxy oder Server

Die App ist immer kostenlos. Fangen Sie mit einem Knopf an. Wenn Sie eine feste Adresse möchten, nutzen Sie einen gekauften Proxy. Haben Sie ein VPN gekauft? Dann nutzen Sie die App dieses VPNs.

|  | Kostenlose Server von anderen Menschen | Ihr eigener Proxy | Ihr eigener Server – für Erfahrene |
| --- | --- | --- | --- |
| **Preis** | Kostenlos | Der Preis des Anbieters | Miete für einen kleinen Server bei einem Hosting-Anbieter |
| **Geschwindigkeit** | Jedes Mal anders. Die App nimmt den schnellsten gefundenen Server. | Meist gleichbleibend, abhängig vom Anbieter | Gleichbleibend, Sie teilen ihn mit niemandem |
| **Wer sieht, welche Webseiten Sie öffnen** | Die fremde Person, die den Server betreibt. Bei einem kostenlosen Proxy oder ohne Server auch Ihr Internetanbieter | Der Anbieter und Ihr Internetanbieter | Der Hosting-Anbieter sieht die Adressen und weiß, wer bezahlt |
| **Geeignet für** | Webseiten, Nachrichten und Videos. Nicht für Passwörter oder Bankgeschäfte | Den Alltag, eine feste Adresse und ein Land Ihrer Wahl | Den Alltag, E-Mail und Arbeit sowie zum Teilen mit Ihrer Familie |
| **So fangen Sie an** | [Klicken Sie auf einen Knopf](docs/start/connect.de.md) | [Fügen Sie die Zeile des Anbieters ein](docs/start/own-proxy.de.md) | [Lassen Sie die App den Server einrichten](docs/start/own-server.de.md) |

## Was die App alles kann

| Was die App kann | Auf dem Computer | Auf einem Android-Telefon |
| --- | --- | --- |
| Gesperrte Webseiten mit einem Knopf öffnen | ✓ | ✓ |
| Das Land auswählen | ✓ | ✓ |
| Über den eigenen Proxy verbinden | ✓ | ✓ |
| Die Bank vom VPN ausnehmen | ✓ | ✓ |
| Herausfinden, warum eine Website nicht aufgeht | ✓ | ✓ |
| Einen Weg finden, den KI-Dienste akzeptieren | ✓ |  |
| Telegram ohne Server wieder nutzen | ✓ |  |
| Server als Reserve speichern, falls sich nur zugelassene Webseiten öffnen | ✓ | ✓ |
| Kostenlose Proxys finden und auf Ihren Webseiten prüfen | ✓ |  |
| Eine Adresse für Programme, dahinter wechselnde Proxys | ✓ |  |
| Die App ohne Internet weitergeben | ✓ | ✓ |
| Nach einem Neustart wieder verbinden | ✓ | ✓ |
| Sich selbst aktualisieren | ✓ | ✓ |
| API, MCP, n8n und Docker | ✓ |  |

Hat Ihnen die App geholfen? Klicken Sie oben auf dieser Seite auf den Stern. So finden auch andere die App.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### VPN auf Ihrem Computer

- **[Ein Knopf](docs/start/connect.de.md).** Die App sucht selbst einen Weg: ohne Server, über kostenlose Server oder geprüfte kostenlose Proxys.
- **[Land](docs/start/connect.de.md).** Das schnellste oder ein anderes aus der Liste.
- **[Ihr eigener Proxy](docs/start/own-proxy.de.md).** Fügen Sie die Zeile des Anbieters ein und klicken Sie auf **Prüfen und verbinden**.
- **[Wenn ein Server ausfällt](docs/start/connect.de.md),** wechselt die App zum nächsten funktionierenden. Wenn Sie kostenlose Server erlaubt haben, kann es einer davon sein.
- **[Der ganze Computer oder der Browser](docs/start/whole-computer.de.md).** Mit einem Schalter nehmen Sie alle Programme mit. Ohne ihn bedient das VPN den Browser und die meisten Programme.
- **[Welche Webseiten](docs/start/whole-computer.de.md).** Alle, nur die auf Ihrer Liste oder alle außer denen auf Ihrer Liste, zum Beispiel Ihrer Bank.
- **[Diese Webseiten müssen sich öffnen](docs/start/connect.de.md).** Geben Sie bis zu acht an. Die App verbindet sich nur über einen Weg, der alle öffnet.
- **[Meine Adresse immer verbergen](docs/start/connect.de.md).** Die App überspringt dann Wege ohne Server. Ohne **Ganzer Computer** können Anrufe im Browser und manche Programme weiterhin am VPN vorbeigehen.
- **[Offline bleiben, wenn die Verbindung abbricht](docs/start/whole-computer.de.md).** Anfangs ist die Funktion aus. Webseiten im Browser warten dann auf das VPN, statt daran vorbei zu öffnen. Für alle Programme schalten Sie zusätzlich **Ganzer Computer** ein.
- **[Nach einem Neustart wieder verbinden](docs/start/connect.de.md)**, wenn Sie **Beim Start des Computers verbinden** auswählen. Ist **Ganzer Computer** eingeschaltet, klicken Sie selbst auf **Verbinden**: Das System fragt jedes Mal nach Ihrer Erlaubnis.
- **[Menü neben der Uhr](docs/start/connect.de.md)** auf dem Mac. Unter Windows schalten Sie zuerst **Erweiterter Modus** ein, dann **Anleitung → Der Hintergrunddienst → Systemleisten-Symbol anzeigen** und klicken auf **Anwenden**.
- **[Eine Website ohne Server öffnen](docs/start/site-does-not-open.de.md).** Die App sendet den Namen der Website in Teilen. So übersehen manche Sperren ihn.
- **[Telegram](docs/start/telegram.de.md).** Nachrichten kommen ohne Server und ohne Konto irgendwo wieder an.
- **[Verschlüsseltes DNS](docs/manual.en.md#open).** Die App fragt die Adressen von Webseiten über einen geschützten Kanal ab. Antwortet dort niemand, fragt sie wie bisher Ihr Netz.
- **[Eine andere Adresse](docs/manual.en.md#open).** Nehmen Sie einen anderen Server oder eine neue Adresse für Ihr Modem, Ihren mobilen Proxy oder Cloud-Server.
- **[Warum sich eine Website nicht öffnet](docs/start/site-does-not-open.de.md).** Geben Sie die Adresse ein. Die App erklärt den wahrscheinlichen Grund und zeigt einen passenden Knopf.

### Android

- **[Derselbe Knopf auf dem Telefon](docs/start/phone-android.de.md).** Unsere eigene App, ohne Computer und ohne Konto.
- **[Länder](docs/start/phone-android.de.md).** Das schnellste oder ein Land Ihrer Wahl.
- **[Welche Apps das VPN nutzen](docs/start/phone-android.de.md).** Lassen Sie Ihre Bank und andere Apps außen vor.
- **[Ihr eigener Proxy](docs/start/phone-android.de.md).** Fügen Sie die Zeile des Anbieters ein oder scannen Sie einen Code.
- **[Eine Website öffnet sich nicht?](docs/start/phone-android.de.md)** Das Telefon findet den Grund selbst heraus.
- **[Mit einer nahestehenden Person teilen](docs/start/without-internet.de.md).** Die App lässt sich auch ohne Internet von Telefon zu Telefon übertragen.

Die Android-App wurde mit Android 10 und 14 im Emulator getestet und hat sich auf einem echten Telefon verbunden. In einem Netz mit echten Sperren hat sie noch niemand ausprobiert.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN auf einem Telefon: verbunden, Land und Geschwindigkeit" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: die Seite Länder; Balken zeigen, wie schnell jedes Land antwortet" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: die Seite Eigener Proxy mit der Schaltfläche Prüfen und verbinden" width="30%"></p>

### iPhone: drei Wege

- **[Ohne etwas Eigenes](docs/start/phone-iphone.de.md).** Der Computer findet kostenlose Server und gibt dem Telefon eine Liste, die sich selbst erneuert.
- **[Ohne App](docs/start/phone-iphone.de.md).** Das iPhone geht über Ihren Computer und dasselbe WLAN ins Internet.
- **[Mit Ihrem eigenen Proxy](docs/start/phone-iphone.de.md).** Nach einem Code von Ihrem Computer funktioniert das Telefon ohne ihn.

Diese Wege wurden ohne ein echtes iPhone getestet.

### KI-Dienste

- **[Richtig prüfen](docs/start/ai-services.de.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney und Mistral: Lässt Sie jeder Dienst mit Ihrer Adresse und aus Ihrem Land hinein?
- **[Einen Weg finden und verbinden](docs/start/ai-services.de.md).** Wählen Sie die benötigten Dienste aus. Die App sucht eine Adresse, die alle akzeptieren.

### Netze, in denen nur zugelassene Webseiten öffnen

- **[Finden Sie heraus](docs/start/allowed-sites-only.de.md),** ob Ihr Netz dazugehört. Bisher kennt die App nur die zugelassenen Websites eines Landes. Die Anleitung zeigt, wie Sie von Hand prüfen.
- **[Vorrat anlegen](docs/start/allowed-sites-only.de.md).** Solange das Netz noch offen ist, speichert die App bis zu 200 erreichbare Server für den Tag, an dem sich nichts mehr herunterladen lässt.

Niemand kann versprechen, dass es einen Weg aus so einem Netz gibt. Das hängt vom Betreiber und der Region ab und kann sich täglich ändern.

### Für andere Menschen

- **[Die App ohne Internet weitergeben](docs/start/without-internet.de.md).** Auf einem USB-Stick, über WLAN oder mit Codes auf dem Bildschirm.
- **[Mit Passwort schützen](docs/start/without-internet.de.md).** Funktionierende Server können in einer geschützten Datei mitgegeben werden.
- **[Ein Telefon verbinden](docs/start/phone-iphone.de.md)** – mit einem QR-Code.

### Proxys

- **[Kostenlose Listen](docs/start/find-free-proxies.de.md).** 112 öffentliche Listen sind von Anfang an eingeschaltet. Sie können eigene hinzufügen.
- **[Ihre Proxys in jedem Format](docs/start/own-proxy.de.md).** Fügen Sie eine Zeile, Tabelle, Nachricht des Anbieters oder einen Link ein.
- **[VPN über kostenlose Proxys](docs/start/free-proxies-vpn.de.md).** Die App verbindet nur, wenn sich Ihre Webseiten über den Proxy öffnen.
- **[Prüfungen Ihrer Webseiten](docs/start/check-my-list.de.md).** Echte Anfragen, so oft Sie möchten, mit der Antwort, die Sie erwarten.
- **[Land, Geschwindigkeit und Antwortzeit](docs/speed-test.md)** jedes Proxys.
- **[Anonymität](docs/manual.en.md#check).** Prüfen Sie, ob ein Proxy Ihre eigene Adresse an die Website weitergibt.
- **[Gefälschte Zertifikate](docs/start/free-proxies-vpn.de.md).** Ein Proxy, bei dem der Austausch des Zertifikats einer geprüften Website erkannt wird, wird aussortiert.
- **[Gründe](docs/manual.en.md#check).** Die App erklärt jeden Fehler: keine Antwort, falsches Passwort, Ablehnung durch die Website und mehr.
- **[Verlauf](docs/manual.en.md#check).** Frühere Prüfungen bleiben gespeichert. So sehen Sie, welche Proxys länger halten.
- **[Zeitpläne](docs/schedule-cli.md).** Die App prüft zu den von Ihnen festgelegten Zeiten erneut, auch auf einem Heimserver.
- **[Bezahlte Konten](docs/provider-adapters.md).** Laden Sie Ihre Liste vom Anbieter und vergleichen Sie Anbieter anhand Ihrer eigenen Webseiten.
- **[Einfach mit Ihrem Router zu Hause](docs/start/find-free-proxies.de.md).** Wenn der Router neue Verbindungen ablehnt, sucht die App langsamer und versucht es erneut.

<a href="docs/start/find-free-proxies.de.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="Die App hat funktionierende Proxys gefunden und zeigt die Schaltfläche Kopieren" width="100%"></a>

### Eine Adresse für Ihre Programme

- **[Eine Adresse](docs/start/one-address.de.md),** `127.0.0.1:8899` mit Benutzername und Passwort nimmt HTTP und SOCKS5 an und leitet jede Verbindung über einen funktionierenden Proxy.
- **[Automatisch wechseln](docs/exit-rotation.md)**, wenn eine Verbindung fehlschlägt oder alle paar Minuten, sobald Sie es einschalten. Lehnt eine https://-Website ab, klicken Sie auf **Jetzt wechseln** oder lassen Sie Ihr Skript den Wechsel anfordern.
- **[Eigene und bezahlte Proxys](docs/exit-rotation.md)** sind ebenfalls dabei. Für bezahlte gilt ein Tageslimit.
- **[Mobile Proxys](docs/exit-rotation.md).** Die App ruft den Link des Anbieters auf und wartet auf die neue Adresse.
- **[Eine Adresse beibehalten](docs/manual.en.md#gateway).** Ein Sitzungsname im Login hält den Proxy so lange fest, wie Sie es einstellen.
- **[Gruppen](docs/group-ports.md).** Ein Port für ein Land, ein anderer für eine andere Aufgabe.
- **[Ihr Heimnetz](docs/manual.en.md#gateway).** Andere Geräte können die Adresse mit einem Passwort nutzen.

### Export

- **[Dateien](docs/manual.en.md#export).** TXT, CSV, JSON, eine Liste für proxychains, eine PAC-Datei oder Ihr eigenes Format.
- **[Antidetect-Browser](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin und Kameleo.
- **[Clash und sing-box](docs/manual.en.md#export).** Fertige Profile für diese Programme.
- **[Ihr eigener IPv6-Bereich](docs/ipv6-prefix.md).** Aus einem gemieteten Server wird ein Proxy mit neuer Adresse für jede Verbindung.

### Automatisierung

- **[API](docs/api.md).** Prüfungen starten und Ergebnisse über lokales HTTP abrufen.
- **[MCP](docs/mcp-status.md).** Ein lokaler Server für KI-Agenten. Er liest nur, bis Sie mehr erlauben.
- **[n8n](docs/n8n.md).** Community-Nodes `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Prüfungen, API und Gateway auf einem Server oder NAS.
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- **[Browser-Erweiterung](docs/browser-extension.md)** für Chrome und Firefox. Fertige Dateien gibt es auch für [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) und [Crawlee](docs/crawlee.md).
- **[Kommandozeile](docs/guide.md).** Fast alles geht auch im Terminal: mit dem Python-Paket `proxy-workbench --help`, mit dem Windows-Installationsprogramm `proxy-workbench-cli --help`.

### Komfort und Datenschutz

- **12 Sprachen,** ein dunkles und ein helles Design.
- **[Die App aktualisiert sich selbst](docs/auto-update.md)** von GitHub und prüft die Datei zuerst. Auf dem Mac ist der letzte Schritt Ihre Sache, und Android fragt vielleicht nach einer Bestätigung. Sie können das ausschalten.
- **Kein Konto** und keine Nutzungsstatistik.
- **[Ihre Links und Ergebnisse bleiben auf Ihrem Computer](docs/privacy.md),** zusammen mit den Einstellungen in einem Ordner.
- **[Auf einen anderen Computer umziehen](docs/start/new-computer.de.md).** Beenden Sie die App und kopieren Sie den gesamten Datenordner selbst. Die eingebaute Kopie enthält Ihre VPN-Links, eigenen Server und gespeicherten Proxys nicht.

### Für Fortgeschrittene

- **[Eigenen Server verbinden](docs/start/i-have-a-key.de.md).** Links und Abos: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard und AmneziaWG.
- **[Einen neuen Server auf einmal einrichten](docs/start/own-server.de.md).** Mieten Sie einen mit Debian oder Ubuntu. Die App zeigt jede Änderung und richtet ihn dann ein.
- **[Ihr Internet teilen](docs/start/help-relatives.de.md).** Eine nahestehende Person geht über Ihren Computer ins Internet. Sie legen das Tageslimit fest.
- **[Ihr eigener Eingangsserver](docs/start/own-entry-server.de.md).** In sieben Schritten. Die App prüft die Adresse, bevor Sie mehr dafür bezahlen.
- **[Tor](docs/start/connect.de.md).** Auf Ihrem Computer ist der Tor Browser nötig. Für Netze mit Tor-Sperren gibt es Brücken.
- **[Cloudflare WARP](docs/start/connect.de.md).** Wenn Sie die Bedingungen von Cloudflare annehmen, besorgt die App einen kostenlosen Link.
- **[Psiphon](docs/manual.en.md#open).** Funktioniert mit dem Psiphon-Konsolenprogramm und seiner Einstellungsdatei, die Sie selbst mitbringen.
- **[Wenn sonst nichts durchkommt](docs/manual.en.md#open).** Ein Tunnel über DNS oder ein Server für Anrufe (TURN).
- **[Fremden den Zugang zu Tor erleichtern](docs/manual.en.md#open).** Ihr Computer leitet verschlüsselten Datenverkehr zu den von Ihnen gewählten Zeiten weiter.
- **[Melden, was bei Ihrem Anbieter funktioniert](docs/manual.en.md#open).** Ein Text ohne persönliche Daten, den Sie vor dem Veröffentlichen lesen können.

Zum Einstieg brauchen Sie nichts davon. Probieren Sie zuerst den einen Knopf.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## Anleitungen nach Wunsch

Sie wissen nicht, wo Sie anfangen sollen? [Vier Fragen führen Sie zur passenden Seite](docs/start/choose.de.md).

- **Webseiten öffnen:** [auf diesem Computer](docs/start/connect.de.md) · [auf Android](docs/start/phone-android.de.md) · [auf einem iPhone](docs/start/phone-iphone.de.md) · [mit eigenem Proxy](docs/start/own-proxy.de.md) · [KI-Dienste](docs/start/ai-services.de.md) · [Telegram](docs/start/telegram.de.md) · [auf dem ganzen Computer](docs/start/whole-computer.de.md)
- **Proxys:** [kostenlose finden](docs/start/find-free-proxies.de.md) · [über sie verbinden](docs/start/free-proxies-vpn.de.md) · [eine Liste prüfen](docs/start/check-my-list.de.md) · [eine Adresse für ein Programm](docs/start/one-address.de.md) · [Skripte, KI-Agenten und n8n](docs/start/api-mcp-n8n.de.md)
- **Die App weitergeben:** [ohne Internet](docs/start/without-internet.de.md)
- **Probleme:** [Es funktioniert nicht](docs/start/it-does-not-work.de.md) · [Eine Website öffnet sich nicht](docs/start/site-does-not-open.de.md) · [Nur wenige Webseiten öffnen](docs/start/allowed-sites-only.de.md) · [Auf einen neuen Computer umziehen](docs/start/new-computer.de.md) · [Die App entfernen](docs/start/remove-the-app.de.md)
- **Für Fortgeschrittene:** [eigener Server](docs/start/i-have-a-key.de.md) · [neuer Server](docs/start/own-server.de.md) · [eigener Eingangsserver](docs/start/own-entry-server.de.md) · [Internet teilen](docs/start/help-relatives.de.md)

[Benutzerhandbuch](docs/manual.en.md) · [Alle Dokumente](https://davidvoitenko.github.io/proxy-workbench/guides.de.html) · [Website](https://davidvoitenko.github.io/proxy-workbench/)

## Was Sie vor dem Start wissen sollten

- Kein Weg funktioniert in jedem Netz. Die App probiert mehrere aus, und manchmal hilft keiner davon.
- Das Projekt hat keine eigenen Server und verkauft nichts. Kostenlose Server und Proxys gehören Fremden: Geben Sie dort keine Passwörter ein und öffnen Sie nicht Ihre Bank.
- Ein VPN verbirgt Ihre Adresse vor Webseiten, aber nicht vor dem Betreiber des Servers.
- Eine bestandene Prüfung gilt für diese Website und diesen Moment.
- Die Gesetze zu VPNs und gesperrten Webseiten unterscheiden sich von Land zu Land. Informieren Sie sich über die Regeln an Ihrem Wohnort.
- Die Android-App wurde mit Android 10 und 14 im Emulator getestet und hat sich auf einem echten Telefon verbunden. In einem Netz mit echten Sperren hat sie noch niemand ausprobiert.
- Das VPN auf dem Computer wurde mit einem echten Kern, einem echten Ubuntu-Server und dem echten Tor-Netz getestet, aber ebenfalls nicht in einem Netz mit echten Sperren. [Was getestet wurde](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Datenschutz

Kein Konto, keine Nutzungsanalyse und keine automatischen Absturzberichte. Ihre Links und Ergebnisse bleiben auf Ihrem Computer.<br>
Webseiten, Server und Proxys, mit denen Sie sich verbinden, sehen Ihre Anfragen. [Was wo gespeichert wird](docs/privacy.md)

## Für Entwickler

Python 3.11 und neuer, eine lokale Weboberfläche und eine native Android-App. [Wie der Code aufgebaut ist und getestet wird](CONTRIBUTING.de.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Pläne](docs/next.de.md) · [Änderungen](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

Erzählen Sie uns, was bei Ihrem Anbieter funktioniert und was nicht: [Diskussionen](https://github.com/DavidVoitenko/proxy-workbench/discussions), in jeder Sprache. Möchten Sie Code schreiben? Suchen Sie sich ein [Issue für den Einstieg](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) aus. Darin stehen die betroffenen Dateien und wie Sie das Ergebnis prüfen. Die Schritte finden Sie in [CONTRIBUTING.md](CONTRIBUTING.de.md).

Danke an alle, die geholfen haben:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Lizenz

[MIT](LICENSE). Die Android-App hat eine eigene Lizenz, [GPL-3.0](native/android-vpn/LICENSE).
