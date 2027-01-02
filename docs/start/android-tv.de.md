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

Sie wissen nicht, welches System Ihr Fernseher hat? [Welcher Weg passt zu meinem Fernseher](tv-brands.de.md). Für einen Fire TV Stick siehe [Fire TV](fire-tv.de.md) (er benötigt Fire OS 7 oder neuer). Für Tizen und webOS siehe [Samsung und LG](tv-samsung-lg.de.md).

**Die benötigte Taste: Verbinden**

## Auf Android TV, Google TV, einer TV-Box oder Fire TV

Sie benötigen Android 8 oder neuer ([Was unter Android 8 und 9 anders ist](../phone/old-android.md)). Laden Sie `android-arm64.apk` herunter. Falls der Fernseher die Datei nicht akzeptiert, nehmen Sie `android-armv7.apk`. Siehe [Welche Datei soll ich nehmen?](../phone/personal-vpn-android.md#which-file-to-take).

### So übertragen Sie die APK auf den Fernseher

- **Von einem Computer in Ihrem Heimnetz.** Verbinden Sie beide Geräte mit demselben vertrauenswürdigen Heimnetz. Aktivieren Sie in den Entwickleroptionen des Fernsehers das Netzwerk-Debugging (bzw. das WLAN-Debugging auf neuerem Android TV und Google TV oder ADB-Debugging auf Fire TV mit Fire OS 7 oder neuer). Öffnen Sie Proxy Workbench auf dem Computer und gehen Sie zu **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Fernseher und Konsole → Android TV, Google TV oder Fire TV → Fernseher suchen**. Suche und Übertragung laufen direkt zu lokalen Geräten, am VPN vorbei. Das WLAN-Debugging mit Kopplungscode nutzt die auf dem Computer installierten Android Platform Tools (`adb`). Prüfen Sie die Adresse des Fernsehers, drücken Sie **Auf dem Fernseher installieren** und bestätigen Sie das Debugging am Fernseher (wählen Sie nur dieses Mal zulassen und lassen Sie „Immer zulassen“ ausgeschaltet). Der Computer prüft vor dem Senden SHA-256 und Signatur der APK. Schalten Sie das Debugging nach der Installation aus und entfernen Sie diesen Computer auf dem Fernseher aus den gekoppelten Geräten.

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

Mit der Fernbedienung:

- Kleine Tasten in einer Zeile, etwa der Stern und die drei Punkte eines Servers: Drücken Sie auf der Zeile den Pfeil nach rechts. Der Pfeil nach links führt zurück.
- Lange Seiten wie **Länder** und **Mehr**: Der Pfeil nach links führt von jeder Zeile direkt zu den Tabs am unteren Rand.
- Lange Texte verschieben Sie mit dem Pfeil nach unten, auch dort, wo es nichts zu drücken gibt.
- **Links.** Wenn der Fernseher keinen Browser hat, zeigt er die Adresse und einen Code für Ihr Handy an.
- **Eigener Server ohne Tippen.** Öffnen Sie **Mehr → Eigener Server oder Proxy → Auf dem Handy eingeben**. Verbinden Sie das Handy mit demselben WLAN, scannen Sie den Code, fügen Sie den Link oder die Zeile ein und drücken Sie **An den Fernseher senden**. Der Fernseher zeigt, was angekommen ist, und fragt vor dem Speichern nach. Der Text geht unverschlüsselt über das WLAN; tun Sie das also nur in Ihrem Heimnetz. Die Seite auf dem Handy funktioniert, solange der Code auf dem Bildschirm steht, höchstens 15 Minuten lang.

Wenn die App direkt auf dem Fernseher läuft, gehen App-Store, Videos, Downloads und Apps über das VPN. Apps, die Sie unter **Mehr → Apps über VPN** ausschalten, gehen direkt ins Internet. Online-Spiele über UDP funktionieren, wenn der gewählte Server UDP durchlässt.

Wenn Sie die App nicht installieren möchten, gibt es auf Android TV und Google TV auch einen manuellen Proxy unter **Einstellungen → Netzwerk & Internet → Ihr WLAN-Netzwerk → Proxy-Einstellungen → Manuell**. Teilen Sie die Verbindung wie unter [Fernseher, Konsole oder Router](tv-console-router.de.md) beschrieben von einem Handy oder Computer aus. Die App direkt zu installieren ist jedoch besser.

## Fernseher ohne Android: Samsung, LG und andere

Bei den meisten Samsung-Fernsehern für zu Hause (Tizen) und LG-Fernsehern (webOS) gibt es in den Netzwerkeinstellungen keine Proxy-Einstellung: Dort können Sie nur IP und DNS einstellen. Einen manuellen Proxy gibt es nur bei einigen älteren oder gewerblichen Modellen.

- **Apple TV (tvOS).** Apple-TV-Modelle für Verbraucher haben in den WLAN- oder Netzwerkeinstellungen kein Menü für einen manuellen Proxy (Proxys werden bei tvOS nur über Konfigurationsprofile mit MDM oder Apple Configurator eingerichtet). Nutzen Sie eine kostenlose VPN-App aus dem App Store (tvOS 17 oder neuer), das Heim-Gateway, einen Router, AirPlay-Bildschirmsynchronisierung des ganzen Bildschirms oder ein HDMI-Kabel. Siehe [Apple TV über ein VPN](apple-tv.de.md).
- **Wenn der Fernseher eine Proxy-Einstellung hat.** Teilen Sie das VPN von einem Android-Handy (**Mehr → VPN teilen**) oder von einem Computer (**Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Fernseher und Konsole**). Geben Sie die Adresse und den Port in den Proxy-Einstellungen des Fernsehers ein, lassen Sie Benutzername und Passwort leer und tippen Sie auf **Ja, zulassen**. Über den Proxy laufen App-Store, Videos und Downloads (nur TCP). Online-Spiele über UDP und Apps, die den Proxy des Fernsehers ignorieren, umgehen ihn. Wenn Sie das Teilen beenden, schalten Sie den Proxy am Fernseher aus, damit er wieder Internet hat.
- **HDMI-Kabel oder Spiegelung des ganzen Bildschirms.** Verbinden Sie einen Computer mit Proxy Workbench per HDMI-Kabel mit dem Fernseher und öffnen Sie das Video auf dem Computer. Die Übertragungs- oder AirPlay-Taste im Videoplayer hilft nicht, da der Fernseher das Video selbst und damit am VPN vorbei lädt. Spiegeln Sie stattdessen den ganzen Bildschirm (einige kostenpflichtige Dienste verbieten das Spiegeln).
- **Heim-Gateway auf Linux.** Wenn Sie einen dauerhaft laufenden Linux-Computer mit Docker haben, der per Ethernet-Kabel mit dem Router verbunden ist, können Sie [VPN für das ganze Zuhause](home-gateway.de.md) betreiben und auf einem Samsung-, LG- oder Apple-TV-Gerät nur IP, Gateway und DNS eintragen, ohne den Router zu ändern.
- **Router.** Ein Router mit WireGuard oder OpenClash und [eigenem Server](i-have-a-key.de.md) funktioniert auch bei ausgeschaltetem Computer. Siehe [Fernseher, Konsole oder Router](tv-console-router.de.md).

## Wenn es nicht geklappt hat

- **Die APK lässt sich nicht installieren.** Versuchen Sie `android-armv7.apk` und prüfen Sie, ob auf dem Gerät Android 8 oder neuer läuft.
- **Die TV-Box zeigt die Abfrage zur Android-VPN-Berechtigung nicht an.** Manche TV-Boxen entfernen diesen Dialog; die App weist darauf hin. Verwenden Sie stattdessen ein HDMI-Kabel oder einen Router.
- **Auf Samsung, LG oder Apple TV fehlt das Proxy-Menü.** Bei üblichen Tizen-, webOS- und tvOS-Modellen für zu Hause ist das normal. Verwenden Sie einen Router, spiegeln Sie den ganzen Bildschirm oder nutzen Sie ein HDMI-Kabel.
- **Der Fernseher hat nach dem Ende des Teilens kein Internet mehr.** Schalten Sie den manuellen Proxy in den Netzwerkeinstellungen des Fernsehers aus.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
