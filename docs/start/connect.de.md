---
layout: guide
lang: de
title: "Gesperrte Websites mit einer Taste öffnen"
description: "Klicken Sie auf Verbinden. Die App sucht kostenlos und ohne Konto nach einem Weg."
entrance: open
order: 1
---

# Gesperrte Websites mit einer Taste öffnen

[English](connect.md)

Das ist ein kostenloses VPN für Ihren Computer. Sie drücken einen Knopf, und die App sucht nach einer Verbindung, die funktioniert. Sie brauchen weder ein Konto noch Einstellungen.

**Der Knopf, den Sie brauchen: Verbinden**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). 
2. Klicken Sie auf **Verbinden**. Beim ersten Mal fragt die App nach kostenlosen Servern. Sie werden von Fremden betrieben, die sehen, welche Websites Sie öffnen: Für Websites und Videos ist das in Ordnung, für Passwörter und Bankgeschäfte nicht. Klicken Sie auf **Verstanden, verbinden** oder auf **Nur ohne fremde Server**, wenn Sie diese nicht nutzen möchten.
3. Warten Sie. Meist dauert es weniger als eine Minute.
4. Sobald **Sie sind verbunden** oder **Eingeschaltet, ohne Server** angezeigt wird, öffnen Sie die Website, die vorher nicht erreichbar war.
5. Wenn Sie fertig sind, klicken Sie auf **Trennen**.

![Die App ist verbunden: großer runder Knopf, Land und Geschwindigkeit](../assets/screenshots/open/connected.de.webp)

> **Gut zu wissen.** Wenn die App über einen kostenlosen Proxy oder ohne Server verbindet, sieht Ihr Internetanbieter weiterhin, welche Websites Sie öffnen.

## Wenn es nicht funktioniert

[Drei Fragen, ein Schritt](it-does-not-work.de.md#tree)

- **„Noch nicht geklappt“.** Das Internet funktioniert, aber dieses Netzwerk blockiert alle Verbindungen, die die App gefunden hat. Drücken Sie **Erneut versuchen**.
- **Es hat nicht geholfen.** Lassen Sie die App geöffnet und wechseln Sie zu einem anderen WLAN oder zum Hotspot eines Handys. Eineinhalb Stunden lang erkennt die App ein neues Netzwerk und sucht automatisch erneut. Passiert nichts? Klicken Sie auf **Erneut versuchen**.
- **„Dieses Netzwerk verlangt zuerst eine Anmeldung oder Zahlung.“** Öffnen Sie eine beliebige Webseite im Browser und erledigen Sie das. Die Suche wird automatisch fortgesetzt.
- **Nichts hilft.** Versuchen Sie es später oder in einem anderen Netz noch einmal: Kostenlose Server kommen und gehen. Haben Sie einen Proxy gekauft, [verbinden Sie sich darüber](own-proxy.de.md).
- **Eine Website lässt sich weiterhin nicht öffnen.** Drücken Sie **Alle Wege und Einstellungen** und dann **Herausfinden, warum sich eine Seite nicht öffnet**. [Geben Sie die Adresse ein](site-does-not-open.de.md).
- **Ein Programm nutzt das VPN nicht.** Schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein.
- **Die Bank funktioniert nicht.** Drücken Sie währenddessen **Trennen** oder [lassen Sie die Bank am VPN vorbeigehen](whole-computer.de.md#nur-bestimmte-websites).
- **Nach einem Absturz ist das Internet weg.** Starten Sie die App neu. [Mehr dazu](it-does-not-work.de.md#das-internet-ist-ganz-weg)

## Was Sie noch tun können

- **Ein Land auswählen.** Klicken Sie auf **Land**. Anfangs ist **Das schnellste** ausgewählt. Während Sie verbunden sind, klicken Sie auf die Karte mit dem Ländernamen.
- **Einfache Ansicht und nächste Schritte.** Der erste Bildschirm weist darauf hin, dass beide Bereiche im Menü bleiben und sich die Startseite unten im Fenster ändern lässt. **Einfache Ansicht** lässt nur einen großen Verbindungsknopf und Sicherheitshinweise übrig. Leere Bereiche und Fehlermeldungen zeigen einen klaren Knopf für den nächsten Schritt.
- **Nichts tun, wenn ein Server ausfällt.** Die App wechselt selbst zum nächsten. Wenn keiner Ihrer Server oder Proxys antwortet, fragt sie Sie, bevor sie einen Server von jemand Fremdem nimmt. Bis Sie antworten, öffnen sich keine Websites.
- **Das Fenster schließen.** Die Verbindung bleibt bestehen. Zum Trennen öffnen Sie Proxy Workbench erneut. Auf dem Mac geht das auch über das Menü neben der Uhr.
- **Den Computer neu starten.** Aktivieren Sie unter **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen** die Option **Beim Start des Computers verbinden**. Dann startet die App und verbindet sich erneut. Wenn **Ganzer Computer** eingeschaltet ist, drücken Sie selbst auf **Verbinden**: Das System fragt jedes Mal nach Ihrer Zustimmung.
- **Websites angeben, die erreichbar sein müssen.** Drücken Sie **Alle Wege und Einstellungen**, dann **Seiten festlegen, die sich öffnen müssen** und **Welche Webseiten müssen sich öffnen?** Geben Sie bis zu acht ein und drücken Sie **Speichern**. Die App verbindet sich nur über einen Weg, der alle diese Seiten öffnet.
- **Ihre Adresse immer verbergen.** <a id="always-hide"></a>Manche Wege öffnen eine Website ohne Server. Dann sieht die Website Ihre eigene Adresse. Drücken Sie **Alle Wege und Einstellungen**, dann **Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Meine Adresse immer verbergen** und drücken Sie **Speichern**. Die App überspringt diese Wege dann. Anrufe im Browser und manche Programme können trotzdem am VPN vorbeigehen. Schalten Sie zusätzlich [**Ganzer Computer**](whole-computer.de.md) ein.

<a id="one-command"></a>

## Mit einem Befehl installieren

Beenden Sie Proxy Workbench zuerst. Um das Skript vor dem Ausführen zu lesen, führen Sie nur den Teil vor `|` aus.

**macOS und Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 oder neuer**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Das Skript wählt die neueste Version für Ihren Computer und prüft ihre SHA-256-Prüfsumme gegen GitHub. Der Herausgeber wird dadurch nicht geprüft. Auf einem Mac schauen Sie in `~/Applications` nach und [lesen Sie den Hinweis zum ersten Start](../program/download-warnings.md). Linux erhält einen Menüeintrag und `~/.local/bin/proxy-workbench`. Windows startet den Installer für Ihr Konto.

- **Vorschau:** Ersetzen Sie `| sh` durch `| PW_DRY_RUN=1 sh`. In PowerShell führen Sie zuerst `$env:PW_DRY_RUN='1'` aus.
- **Bestimmte Version wählen:** Genauso mit `PW_VERSION` statt `PW_DRY_RUN` und einer Versionsnummer wie `4.2.0` statt `1`.
- **App entfernen und Daten behalten:** Ersetzen Sie `| sh` durch `| sh -s -- --uninstall`. In einem neuen PowerShell-Fenster führen Sie `$env:PW_UNINSTALL='1'` und danach den Windows-Befehl oben aus. Schließen Sie das Fenster, um die Einstellung zu löschen. Die App setzt zuerst die Systemeinstellungen zurück. Klappt das nicht, bleibt sie installiert und das Skript sagt, [was zu tun ist](remove-the-app.de.md).

Auf Linux und macOS startet das Skript die neue App einmal, bevor es Erfolg meldet. Kann Ihr System sie nicht starten, nennt das Skript den Grund und was hilft. Der Befehl funktioniert auch noch, nachdem sich die App [selbst aktualisiert](../program/auto-update.md) hat. Eine Datei, die weder von diesem Skript noch aus einer unserer Veröffentlichungen stammt, bleibt erhalten.

## Für erfahrene Nutzer

- **Tor.** Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Tor**. Drücken Sie **Tor herunterladen**, falls die App diese Option anbietet, dann **Einschalten**, gehen Sie zurück zur ersten Seite und drücken Sie **Verbinden**. Tor ist langsam. Ihr Anbieter kann sehen, dass Sie Tor nutzen, aber nicht, welche Websites Sie öffnen.
- **Cloudflare WARP.** Ein weiterer kostenloser Weg über das Unternehmen Cloudflare. Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Cloudflare WARP**. Aktivieren Sie **Ich akzeptiere die Bedingungen von Cloudflare** und drücken Sie **Schlüssel holen**. Drücken Sie anschließend erneut **Verbinden**.
- **Mehr.** [Eigenen Server verbinden](i-have-a-key.de.md) oder [Internetverbindung teilen](help-relatives.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
