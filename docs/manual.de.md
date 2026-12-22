---
layout: manual
lang: de
title: "Erste Schritte mit Proxy Workbench"
description: "App installieren, die erste Liste prüfen, das lokale Gateway verbinden und funktionierende Proxys exportieren. Kurzanleitung auf Deutsch."
back_to_top: "Nach oben"
all_guides: "Alle Anleitungen"
---

# Erste Schritte mit Proxy Workbench

*Deutsch · [Vollständiges englisches Handbuch](manual.en.md). Dies ist eine Kurzfassung. Bei Abweichungen ist die englische Fassung maßgeblich.*

[Installation](#install) · [Erste Prüfung](#check) · [Gateway](#gateway) · [Export](#export) · [Fehlerbehebung](#help)

<a id="install"></a>

## Proxy Workbench installieren

> **Diese Installationsdateien sind nicht signiert.** Vergleichen Sie den SHA-256-Wert mit einem vertrauenswürdigen Wert für dieselbe Datei. Weicht er ab oder ist keiner verfügbar, öffnen Sie die Datei nicht. [Warnungen beim Download](download-warnings.de.md). Eine Prüfsumme belegt nicht, wer der Herausgeber ist.

- **Mac mit Chip der M-Serie (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Installationsprogramm](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Portable ZIP-Datei](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Python-Wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Vollständiges Quellarchiv](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Sichern Sie vor der Installation Ihren Arbeitsbereich. Unter Windows 11 ARM64 fehlt nach der Anmeldung möglicherweise das Symbol im Infobereich. Drücken Sie **Alt+Tab**, um das Fenster von Proxy Workbench auszuwählen, oder starten Sie die App erneut.

**Wheel installieren.** Aktivieren Sie nach der Überprüfung des SHA-256-Werts eine virtuelle Umgebung mit Python 3.11+. Führen Sie diese Befehle im Download-Ordner aus.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

Unter Linux oder auf einem anderen Computer mit Python 3.11+, Git und pipx installieren Sie den getaggten Quellcode und starten die Desktop-App.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Fehlt nach der Installation die ausführbare Datei, führen Sie `pipx ensurepath` aus und öffnen Sie danach ein neues Terminal. In einem vorhandenen Quellcode-Checkout verwenden Sie `Start.bat`, `Start.command` oder `./run.sh`.

<a id="check"></a>

## Erste Prüfung

1. Verwenden Sie eine Liste, die Sie selbst verwalten. Fügen Sie unter **Quellen** eine Adresse ohne Passwort hinzu. Für Konten mit Zugangsdaten verwenden Sie **Meine Proxys** in einem [Quellcode-Checkout](personal.md).
2. Wählen Sie unter **Scan** eine HTTPS-Seite, die Sie prüfen dürfen. Legen Sie den erwarteten Status fest. Kann die Seite einen Fehler mit HTTP 200 zurückgeben, verlangen Sie zusätzlich ein kurzes Textstück, das nur in einer erfolgreichen Antwort vorkommt.
3. Starten Sie die Prüfung. Öffnen Sie **Ergebnisse → Aktuell** und klappen Sie eine Antwort auf. Vergewissern Sie sich, dass der Dienst wie erwartet geantwortet hat. Eine erfolgreiche Verbindung allein reicht nicht aus.
4. Kopieren oder exportieren Sie einen Treffer. Ist die Liste kurz, sehen Sie sich die Fehler und den Länderfilter an, bevor Sie weitere Adressen prüfen lassen.

![Eine Ergebnistabelle mit Status und Latenz](assets/screenshots/results-dark.png)

Um in der CLI eine lokale Liste ohne Zugangsdaten zu prüfen, setzen Sie Ihren eigenen Dateinamen und Ihre eigene URL ein. Der Befehl legt einen separaten Datenordner an.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Eine Anwendung verbinden

Öffnen Sie **Gateway**, starten Sie den lokalen Listener und kopieren Sie die angezeigte Adresse. Tragen Sie sie in den Proxy-Einstellungen Ihrer Anwendung ein. Typische Werte sind `http://127.0.0.1:8899` und `socks5h://127.0.0.1:8899`. Verwenden Sie den Port, den die App tatsächlich anzeigt. Lassen Sie den LAN-Zugriff ausgeschaltet, sofern Sie den Zugang nicht ausdrücklich freigeben möchten.

Testen Sie Ihre eigene Seite aus dieser Anwendung heraus. Kann ein Browser keine Verbindung herstellen, prüfen Sie, ob das Gateway mindestens einen aktuellen Treffer hat und noch läuft. Stellen Sie die vorherige Proxy-Einstellung des Browsers wieder her, wenn Sie den Listener beenden. Leiten Sie sensiblen Datenverkehr nur über vertrauenswürdige Endpunkte.

<a id="export"></a>

## Ergebnisse exportieren

Setzen Sie unter **Ergebnisse** zuerst die Filter und kontrollieren Sie die Anzahl. Wählen Sie TXT für eine Adresse pro Zeile, CSV für eine Tabelle oder JSON für ein anderes Programm. Exportierte Dateien sind Momentaufnahmen. Prüfen Sie die Aktualität erneut, bevor Sie eine alte Datei verwenden. Zugangsdaten, private Listen und Diagnoseberichte gehören nicht in öffentliche Issues.

Um vorhandene Messwerte ohne neue Prüfung noch einmal zu exportieren, verwenden Sie dasselbe Verzeichnis wie zuvor.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Fehlerbehebung

### Der Fortschritt stockt bei der Geschwindigkeitsmessung

Lassen Sie die URL für die Geschwindigkeitsmessung beim ersten Durchlauf leer. Messen Sie nur eine kleine Auswahl mit einer Datei, die Ihnen gehört. Begrenzen Sie in einem Quellcode-Checkout sowohl die Bytes als auch die gesamte Downloadzeit, zum Beispiel mit `--speedtest-bytes 5000000 --speedtest-timeout 12`. Der Timer umfasst den gesamten Download, auch langsame, ununterbrochene Übertragungen. [Geschwindigkeitslimits](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Es erscheinen keine aktuellen Ergebnisse

Kontrollieren Sie das ursprüngliche Ziel, die erwartete Antwort, den Zeitpunkt der letzten Prüfung und das ausgewählte Profil. Antwortet das Ziel mit 429 oder 503, halten Sie die vorgeschlagene Wartezeit ein. Schlägt nur eine einzelne Anmeldung fehl, prüfen Sie das Konto und das Ablaufdatum in dessen privatem Speicher. [Fehlermeldungen](error-messages.md) · [Ausführliche Anleitung](guide.md)

Nur auf Englisch: [lokale API](manual.en.md#api) · [häufig gestellte Fragen](manual.en.md#faq) · [erweiterte Optionen in den einzelnen Abschnitten](manual.en.md)
