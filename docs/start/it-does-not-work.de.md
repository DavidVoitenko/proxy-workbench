---
layout: guide
lang: de
title: "Es funktioniert nicht: Was nun?"
description: "Finden Sie die angezeigte Meldung und erfahren Sie, was Sie drücken müssen."
entrance: both
order: 1
---

# Es funktioniert nicht: Was nun?

[English](it-does-not-work.md)

**iPhone / iPad**. Prüfen Sie das ausgewählte Profil und den VPN-Schalter in sing-box. Falls der Kurzbefehl nicht funktioniert, schalten Sie das VPN dort ein. Aktualisieren Sie die Serverliste, wählen Sie ein anderes Land und prüfen Sie erneut. [So nutzen Sie die zusätzlichen Optionen](iphone-auto-switch.de.md) · [Ohne Apps und App Store](iphone-built-in-vpn.de.md)

Wählen Sie am Computer links **Internet** aus und sehen Sie sich die große Zeile an. Dort steht, was los ist. Öffnen Sie auf einem Android-Handy zuerst [Ist alles in Ordnung?](#ist-alles-in-ordnung). Wird links kein **Internet** angezeigt? Laden Sie Version 4.0.0 oder neuer von der [Downloadseite](https://proxyworkbench.com/download.de.html) herunter.

**Die Taste, die Sie brauchen: Erneut versuchen**

## Was in der Zeile steht

| Sie sehen | Was Sie tun können |
| --- | --- |
| **Nicht verbunden** | Drücken Sie die große runde Taste. |
| **Server wird gesucht** seit mehr als drei Minuten | Drücken Sie die Taste zum Anhalten und dann noch einmal. |
| **Sie sind verbunden** oder **Eingeschaltet, ohne Server**, aber eine Webseite bleibt geschlossen | Laden Sie die Seite neu. Ist sie immer noch geschlossen? Drücken Sie **Alle Wege und Einstellungen** und dann **Herausfinden, warum sich eine Seite nicht öffnet**. [Geben Sie ihre Adresse ein](site-does-not-open.de.md). |
| **Schwache Verbindung** | Warten Sie eine Minute. Die App sucht einen anderen Server. |
| **Noch nicht geklappt** | Drücken Sie **Erneut versuchen** und probieren Sie dann ein anderes WLAN oder den Hotspot eines Handys. |
| **Kein Internet** | Prüfen Sie das WLAN oder das Kabel. Ohne Internet kann die App nicht helfen. |

## Ihr eigener Proxy antwortet nicht

1. Drücken Sie **Alle Wege und Einstellungen**, dann **Für Fortgeschrittene** und **Meine Server**.
2. Drücken Sie **Alle prüfen**. Bei einem funktionierenden Proxy oder Server wird eine Zahl angezeigt, zum Beispiel **84 ms**.
3. Steht bei allen **Funktioniert nicht**? Bitten Sie den Anbieter um einen anderen Proxy. Oder entfernen Sie die Einträge, wechseln Sie zurück zu **Internet** und drücken Sie **Verbinden**: Die App sucht dann nach kostenlosen Servern.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Geprüfte Serverliste mit Antwortzeiten und der Markierung Funktioniert nicht -->

## Das Internet ist ganz weg

Fotografieren Sie diesen Abschnitt jetzt. Ohne Internet können Sie ihn später nicht öffnen.

1. Starten Sie Proxy Workbench und wählen Sie **Internet**. Wird angezeigt, dass die Netzwerkeinstellungen des Computers noch nicht wiederhergestellt sind? Drücken Sie **Details** und dann **Einstellungen wiederherstellen**. Steht auf der großen Taste **Trennen**, drücken Sie darauf.
2. Die App startet nicht? Schalten Sie den Proxy manuell aus.
   - **Windows:** Öffnen Sie **Einstellungen → Netzwerk und Internet → Proxy** und suchen Sie **Manuelle Proxyeinrichtung**. Unter Windows 11 drücken Sie die Taste neben **Proxyserver verwenden**, schalten den Schalter aus und drücken **Speichern**. Unter Windows 10 schalten Sie **Proxyserver verwenden** aus.
   - **Mac:** Öffnen Sie **Systemeinstellungen → Netzwerk**, wählen Sie Ihre Verbindung und dann **Details → Proxys**. Schalten Sie **Webproxy (HTTP)** und **Sicherer Webproxy (HTTPS)** aus und drücken Sie **OK**.

## Ist alles in Ordnung?

Öffnen Sie in der Android-App **Mehr**, dann **Hilfe**, und tippen Sie auf die erste Zeile **Ist alles in Ordnung?**. Dieselbe Zeile erscheint nach einem fehlgeschlagenen Verbindungsversuch auch unter **Weitere Wege**.

1. Tippen Sie auf **Prüfen**.
2. Warten Sie ein paar Sekunden. Die App prüft das Internet, die Einstellungen des Handys, die Serverlisten und das VPN und sagt, was zuerst zu reparieren ist.
3. Jede Zeile zeigt einen Status und, sofern die App helfen kann, eine Taste. Unten steht in einer kurzen Zeile, was zuerst zu tun ist.
4. Wenn Sie dem Projekt schreiben möchten, tippen Sie auf **Bericht kopieren**. Der Text enthält keine Adressen, Netzwerknamen, Webseiten oder App-Namen.

Wenn Sie Ihre Adresse verbergen oder doppelten Schutz verwenden, wird die direkte Netzwerkprüfung übersprungen, es sei denn, Sie stimmen ihr zu.

## Fragen Sie andere

1. Drücken Sie am Computer auf der Fehlerkarte, in der Verbindungsprüfung oder unter **So funktioniert es** auf **Klappt nicht? Schreiben Sie uns**. Tippen Sie auf einem Android-Handy auf der Karte **Noch keine Verbindung** oder unter **Mehr** auf **Klappt nicht? Schreiben Sie uns**.
2. Schreiben Sie, was Sie öffnen wollten und was passiert ist. Lassen Sie Passwörter, Schlüssel und private Adressen weg. Lesen Sie den fertigen Text unter Ihrer Notiz.
3. Wählen Sie **Kopieren, Telegram öffnen** (kein GitHub-Konto nötig) oder **Kopieren, GitHub öffnen** und fügen Sie den Text in den Chat oder eine neue Diskussion ein. Wenn beides gerade gesperrt ist, wählen Sie **Nur kopieren** und schicken Sie den Text später. Die App selbst sendet nichts.

## Wenn es nicht funktioniert

- **Das System lässt Sie die App nicht öffnen.** Lesen Sie, [wie Sie sie sicher öffnen](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Verbunden, aber nichts öffnet sich.** [Fünf Gründe der Reihe nach](connected-but-nothing-opens.de.md).
- **Ein anderes VPN ist im Weg.** [Schalten Sie es aus oder entfernen Sie es](turn-off-vpn.de.md).
- **Geld für ein VPN abgebucht?** [So kündigen Sie](cancel-vpn-subscription.de.md).
- **Es gibt zu wenige Proxys.** Siehe [Funktionierende kostenlose Proxys finden](find-free-proxies.de.md).
- **Die App auf dem Handy funktioniert nicht.** Siehe [Android](phone-android.de.md#wenn-es-nicht-funktioniert) oder [iPhone](phone-iphone.de.md#wenn-es-nicht-funktioniert).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
