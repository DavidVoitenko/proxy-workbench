---
layout: guide
lang: de
title: "Android TV, Google TV, TV-Boxen, Apple TV, Samsung und LG"
description: "Installieren Sie die App auf Android TV, Google TV und Fire TV und erfahren Sie, was auf Apple TV, Samsung und LG funktioniert."
entrance: open
order: 20
---

# Android TV, Google TV, TV-Boxen, Apple TV, Samsung und LG

[English](android-tv.md)

Auf Android TV, Google TV, TV-Boxen und Fire TV (wo sich APK-Dateien installieren lassen) wird die App direkt auf dem Fernseher installiert. Bei Fernsehern ohne Android und bei Apple TV können Sie einen Router, die Spiegelung des ganzen Bildschirms, ein HDMI-Kabel oder, falls verfügbar, eine Proxy-Einstellung verwenden.

Sie wissen nicht, welches System Ihr Fernseher hat? [Welcher Weg passt zu meinem Fernseher](tv-brands.de.md). Für einen Fire TV Stick siehe [Fire TV](fire-tv.de.md) (er benötigt Fire OS 8 oder neuer). Für Tizen und webOS siehe [Samsung und LG](tv-samsung-lg.de.md).

**Die benötigte Taste: Verbinden**

## Auf Android TV, Google TV, einer TV-Box oder Fire TV

Sie benötigen Android 10 oder neuer. Laden Sie `android-arm64.apk` herunter. Falls der Fernseher die Datei nicht akzeptiert, nehmen Sie `android-armv7.apk`. Siehe [Welche Datei soll ich nehmen?](../phone/personal-vpn-android.md#which-file-to-take).

### So übertragen Sie die APK auf den Fernseher

- **Über einen Browser oder Downloader auf dem Fernseher.** Öffnen Sie auf dem Fernseher einen Browser oder die App Downloader, rufen Sie die [Downloadseite](https://proxyworkbench.com/download.de.html) auf und laden Sie die Android-APK herunter.
- **Auf einem USB-Stick.** Laden Sie die APK auf einem Computer herunter, kopieren Sie sie auf einen USB-Stick, schließen Sie den Stick an den Fernseher an und öffnen Sie die Datei mit einem Dateimanager.
- **Von einem Android-Handy über „Über WLAN teilen“.** Öffnen Sie auf dem Handy **Workbench VPN** und tippen Sie auf **Mehr → App teilen → GitHub öffnet sich nicht? → Über WLAN teilen**. Rufen Sie im Browser oder in Downloader auf dem Fernseher im selben WLAN die auf dem Handy angezeigte Adresse auf, geben Sie den Zahlencode ein und laden Sie die APK auch ohne Internet herunter.

### Installation erlauben und mit der Fernbedienung verbinden

Die Menünamen unterscheiden sich je nach Systemversion leicht.

- Öffnen Sie auf Android TV und Google TV **Einstellungen → System → Info** (bei älterem Android TV: **Einstellungen → Geräteeinstellungen → Info**), markieren Sie **Android-TV-OS-Build** (oder **Build**) und drücken Sie siebenmal **OK**, um die Entwickleroptionen freizuschalten. Öffnen Sie dann **Einstellungen → Apps → Sicherheit und Einschränkungen** (oder **Spezieller App-Zugriff → Unbekannte Apps installieren**) und erlauben Sie Ihrem Browser, Downloader oder Dateimanager die Installation.
- Öffnen Sie auf Fire TV **Einstellungen → Mein Fire TV** (oder **Gerät und Software**) **→ Info**. Drücken Sie siebenmal **Auswählen** auf dem Gerätenamen, um die Entwickleroptionen freizuschalten. Drücken Sie **Zurück**, öffnen Sie **Entwickleroptionen** und aktivieren Sie **Unbekannte Apps installieren** (oder **Apps aus unbekannten Quellen**) für Downloader oder Ihren Browser.

1. Installieren Sie die APK und öffnen Sie **Workbench VPN** in der App-Liste des Fernsehers.
2. Ein heller Rahmen markiert das ausgewählte Element. Zuerst ist die große Taste **Verbinden** ausgewählt: Drücken Sie **OK**.
3. Wählen Sie mit den Pfeiltasten **Verstanden, verbinden** oder **Ohne Server anderer** und bestätigen Sie anschließend die Android-Abfrage zur VPN-Berechtigung. Mit **Zurück** gelangen Sie zum vorherigen Bildschirm. Wenn Sie unter die letzte Zeile nach unten drücken, erreichen Sie die Tabs am unteren Rand.
4. Deaktivieren Sie nach der Installation die Berechtigung zum Installieren unbekannter Apps für den Browser oder Downloader.
5. Damit sich die App nach einem Neustart des Fernsehers automatisch startet, öffnen Sie **Mehr → Automatisch einschalten** und aktivieren Sie in den Android-Einstellungen das immer aktive VPN.

Wenn die App direkt auf dem Fernseher läuft, gehen App-Store, Videos, Downloads und Apps über das VPN. Apps, die Sie unter **Mehr → Apps über VPN** ausschalten, gehen direkt ins Internet. Online-Spiele über UDP funktionieren, wenn der gewählte Server UDP durchlässt.

Wenn Sie die App nicht installieren möchten, gibt es auf Android TV und Google TV auch einen manuellen Proxy unter **Einstellungen → Netzwerk & Internet → Ihr WLAN-Netzwerk → Proxy-Einstellungen → Manuell**. Teilen Sie die Verbindung wie unter [Fernseher, Konsole oder Router](tv-console-router.de.md) beschrieben von einem Handy oder Computer aus. Die App direkt zu installieren ist jedoch besser.

## Fernseher ohne Android: Samsung, LG und andere

Bei den meisten Samsung-Fernsehern für zuhause (Tizen) und LG-Fernsehern (webOS) gibt es in den Netzwerkeinstellungen keine Proxy-Einstellung: Dort können Sie nur IP und DNS einstellen. Einen manuellen Proxy gibt es nur bei einigen älteren oder gewerblichen Modellen.

- **Apple TV (tvOS).** Apple-TV-Modelle für Verbraucher haben in den WLAN- oder Netzwerkeinstellungen kein Menü für einen manuellen Proxy (Proxys werden bei tvOS nur über Konfigurationsprofile mit MDM oder Apple Configurator eingerichtet). Nutzen Sie eine kostenlose VPN-App aus dem App Store (tvOS 17 oder neuer), das Heim-Gateway, einen Router, AirPlay-Bildschirmsynchronisierung des ganzen Bildschirms oder ein HDMI-Kabel. Siehe [Apple TV über ein VPN](apple-tv.de.md).
- **Wenn der Fernseher eine Proxy-Einstellung hat.** Teilen Sie das VPN von einem Android-Handy (**Mehr → VPN teilen**) oder von einem Computer (**Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Fernseher und Konsole**). Geben Sie die Adresse und den Port in den Proxy-Einstellungen des Fernsehers ein, lassen Sie Benutzername und Passwort leer und tippen Sie auf **Ja, zulassen**. Über den Proxy laufen App-Store, Videos und Downloads (nur TCP). Online-Spiele über UDP und Apps, die den Proxy des Fernsehers ignorieren, umgehen ihn. Wenn Sie die Freigabe beenden, schalten Sie den Proxy am Fernseher aus, damit er wieder Internet hat.
- **HDMI-Kabel oder Spiegelung des ganzen Bildschirms.** Verbinden Sie einen Computer mit Proxy Workbench per HDMI-Kabel mit dem Fernseher und öffnen Sie das Video auf dem Computer. Die Übertragungs- oder AirPlay-Taste im Videoplayer hilft nicht, da der Fernseher das Video selbst und damit am VPN vorbei lädt. Spiegeln Sie stattdessen den ganzen Bildschirm (einige kostenpflichtige Dienste verbieten das Spiegeln).
- **Heim-Gateway auf Linux.** Wenn Sie einen dauerhaft laufenden Linux-Computer per Ethernet-Kabel am Router mit Docker haben, können Sie [VPN für das ganze Zuhause](home-gateway.de.md) betreiben und auf einem Samsung-, LG- oder Apple-TV-Gerät nur IP, Gateway und DNS eintragen, ohne den Router zu ändern.
- **Router.** Ein Router mit WireGuard oder OpenClash und [eigenem Server](i-have-a-key.de.md) funktioniert auch bei ausgeschaltetem Computer. Siehe [Fernseher, Konsole oder Router](tv-console-router.de.md).

## Wenn es nicht funktioniert

- **Die APK lässt sich nicht installieren.** Versuchen Sie `android-armv7.apk` und prüfen Sie, ob auf dem Gerät Android 10 oder neuer läuft.
- **Die TV-Box zeigt die Abfrage zur Android-VPN-Berechtigung nicht an.** Manche TV-Boxen entfernen diesen Dialog; die App weist darauf hin. Verwenden Sie stattdessen ein HDMI-Kabel oder einen Router.
- **Auf Samsung, LG oder Apple TV fehlt das Proxy-Menü.** Bei üblichen Tizen-, webOS- und tvOS-Modellen für zuhause ist das normal. Verwenden Sie einen Router, spiegeln Sie den ganzen Bildschirm oder nutzen Sie ein HDMI-Kabel.
- **Der Fernseher hat nach dem Ende der Freigabe kein Internet mehr.** Schalten Sie den manuellen Proxy in den Netzwerkeinstellungen des Fernsehers aus.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
