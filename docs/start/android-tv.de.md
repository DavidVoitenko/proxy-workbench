---
layout: guide
lang: de
title: "Android TV, Google TV, TV-Boxen, Samsung und LG"
description: "So installieren Sie die App auf Android TV, Google TV und Fire TV und was Sie bei Fernsehern ohne Android tun können."
entrance: open
order: 18.4
---

# Android TV, Google TV, TV-Boxen, Samsung und LG

[English](android-tv.md)

Auf Android TV, Google TV, TV-Boxen und Fire TV (wenn sich APK-Dateien installieren lassen) installieren Sie die App direkt auf dem Fernseher. Bei Fernsehern ohne Android können Sie eine Proxy-Einstellung verwenden, falls vorhanden, ein HDMI-Kabel anschließen oder einen Router nutzen.

**Die benötigte Taste: Verbinden**

## Auf Android TV, Google TV, einer TV-Box oder Fire TV

Sie benötigen Android 10 oder neuer. Laden Sie `android-arm64.apk` herunter. Falls der Fernseher die Datei nicht akzeptiert, nehmen Sie `android-armv7.apk`. Siehe [Welche Datei soll ich nehmen?](../phone/personal-vpn-android.md#which-file-to-take).

### So übertragen Sie die APK auf den Fernseher

- **Über einen Browser oder Downloader auf dem Fernseher.** Öffnen Sie auf dem Fernseher einen Browser oder die App Downloader, rufen Sie die [Downloadseite](https://davidvoitenko.github.io/proxy-workbench/download.html) auf und laden Sie die Android-APK herunter.
- **Auf einem USB-Stick.** Laden Sie die APK auf einem Computer herunter, kopieren Sie sie auf einen USB-Stick, schließen Sie den Stick an den Fernseher an und öffnen Sie die Datei mit einem Dateimanager.
- **Von einem Android-Handy über „Über WLAN teilen“.** Öffnen Sie auf dem Handy **Workbench VPN** und tippen Sie auf **Mehr → App teilen → Über WLAN teilen**. Rufen Sie im Browser oder in Downloader auf dem Fernseher im selben WLAN die auf dem Handy angezeigte Adresse auf, geben Sie den Zahlencode ein und laden Sie die APK auch ohne Internet herunter.

### Installation erlauben und mit der Fernbedienung verbinden

Die Menünamen unterscheiden sich je nach Systemversion leicht.

- Öffnen Sie auf Android TV und Google TV **Einstellungen → Apps → Sicherheit und Einschränkungen** (oder **Spezieller App-Zugriff → Unbekannte Apps installieren**) und erlauben Sie die Installation für Ihren Browser, Downloader oder Dateimanager. Falls dieser Punkt fehlt, öffnen Sie **Einstellungen → System → Info**, drücken Sie siebenmal auf **Android TV OS-Build** und prüfen Sie das Menü erneut.
- Öffnen Sie auf Fire TV **Einstellungen → Mein Fire TV** (oder **Gerät und Software**) **→ Info**. Drücken Sie siebenmal die Auswahltaste auf dem Gerätenamen, um die Entwickleroptionen freizuschalten. Aktivieren Sie anschließend **Unbekannte Apps installieren** (oder **Apps aus unbekannten Quellen**) für Downloader oder Ihren Browser.

1. Installieren Sie die APK und öffnen Sie **Workbench VPN** in der App-Liste des Fernsehers.
2. Ein heller Rahmen markiert das ausgewählte Element. Zuerst ist die große Taste **Verbinden** ausgewählt: Drücken Sie **OK**.
3. Wählen Sie mit den Pfeiltasten **Verstanden, verbinden** oder **Ohne Server anderer** und bestätigen Sie anschließend die Android-Abfrage zur VPN-Berechtigung. Mit Zurück gelangen Sie zum vorherigen Bildschirm. Wenn Sie unter die letzte Zeile nach unten drücken, erreichen Sie die Tabs am unteren Rand.
4. Deaktivieren Sie nach der Installation die Berechtigung zum Installieren unbekannter Apps für den Browser oder Downloader.
5. Damit sich das VPN nach einem Neustart des Fernsehers automatisch einschaltet, öffnen Sie **Mehr → Automatisch einschalten** und aktivieren Sie in den Android-Einstellungen das dauerhafte VPN.

Wenn die App direkt auf dem Fernseher läuft, gehen App-Store, Videos, Downloads und Apps über das VPN. Apps, die Sie unter **Mehr → Apps über VPN** ausschalten, gehen direkt ins Internet. Online-Spiele über UDP funktionieren, wenn der gewählte Server UDP unterstützt.

## Fernseher ohne Android: Samsung, LG und andere

Bei den meisten Samsung-Fernsehern für zuhause (Tizen) und LG-Fernsehern (webOS) gibt es in den Netzwerkeinstellungen keine Proxy-Einstellung. Dort können Sie nur IP und DNS einstellen. Einen manuellen Proxy gibt es nur bei einigen älteren oder gewerblichen Modellen.

- **Wenn der Fernseher eine Proxy-Einstellung hat.** Teilen Sie das VPN von einem Android-Handy (**Mehr → VPN mit Fernseher teilen**) oder von einem Computer (**Telefon und andere Geräte → Fernseher und Konsole**). Geben Sie die Adresse und den Port in den Proxy-Einstellungen des Fernsehers ein, lassen Sie Benutzername und Passwort leer und tippen Sie auf **Ja, erlauben**. Über den Proxy laufen App-Store, Videos und Downloads. Online-Spiele über UDP und Apps, die den Proxy des Fernsehers ignorieren, gehen daran vorbei. Wenn Sie die Freigabe beenden, schalten Sie den Proxy am Fernseher aus, damit er wieder Internet hat.
- **HDMI-Kabel.** Verbinden Sie einen Computer mit Proxy Workbench per HDMI-Kabel mit dem Fernseher und öffnen Sie das Video auf dem Computer. Die Übertragungstaste im Videoplayer hilft nicht, da der Fernseher das Video selbst und damit am VPN vorbei lädt. Übertragen Sie stattdessen den ganzen Bildschirm. Einige kostenpflichtige Dienste verbieten das Spiegeln.
- **Router.** Ein Router mit WireGuard oder OpenClash und [einem eigenen Server](i-have-a-key.de.md) funktioniert auch bei ausgeschaltetem Computer. Siehe [Fernseher, Konsole oder Router](tv-console-router.de.md).

## Wenn es nicht funktioniert

- **Die APK lässt sich nicht installieren.** Versuchen Sie `android-armv7.apk` und prüfen Sie, ob auf dem Gerät Android 10 oder neuer läuft.
- **Die TV-Box zeigt die Abfrage zur Android-VPN-Berechtigung nicht an.** Manche TV-Boxen entfernen diesen Dialog; die App weist darauf hin. Verwenden Sie stattdessen ein HDMI-Kabel oder einen Router.
- **Auf Samsung oder LG fehlt das Proxy-Menü.** Bei üblichen Tizen- und webOS-Modellen für zuhause ist das normal. Verwenden Sie ein HDMI-Kabel oder einen Router.
- **Der Fernseher hat nach dem Ende der Freigabe kein Internet mehr.** Schalten Sie den manuellen Proxy in den Netzwerkeinstellungen des Fernsehers aus.

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
