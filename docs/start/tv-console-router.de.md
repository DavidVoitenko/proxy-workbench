---
layout: guide
lang: de
title: "Fernseher, Konsole oder Router"
description: "Nutzen Sie das VPN auf einem Fernseher, einer PlayStation, einer Switch, einer Xbox oder im ganzen Zuhause."
entrance: open
order: 18
---

# Fernseher, Konsole oder Router

[English](tv-console-router.md)

Auf einer Konsole oder einem Fernseher lässt sich nicht immer ein VPN installieren. Ihr Computer, Ihr Android-Handy oder Ihr Router kann helfen. Suchen Sie Ihr Gerät.

| Gerät | Was hilft | Muss der Computer eingeschaltet bleiben? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.de.md), [Nintendo Switch und Switch 2](nintendo-switch.de.md), Fernseher mit Proxy-Einstellung | Eine Adresse von einem Android-Handy oder Computer | Ja (oder ein Handy) |
| [Android TV, Google TV, TV-Boxen, Fire TV](android-tv.de.md) | Unsere App direkt auf dem Fernseher | Nein |
| [Xbox](xbox.de.md), [Fernseher ohne Android (Samsung, LG)](android-tv.de.md#fernseher-ohne-android-samsung-lg-und-andere) | Ein Windows-Hotspot, ein Kabel vom Computer oder ein Router | Ja oder ein Router |
| Alles im Zuhause | Ein Router und ein eigener Server | Nein |

Kurzanleitungen nach Gerät: [PlayStation](playstation.de.md) · [Nintendo Switch](nintendo-switch.de.md) · [Xbox](xbox.de.md) · [Android TV, Samsung und LG](android-tv.de.md).

## PlayStation, Nintendo Switch, Fernseher mit Proxy-Einstellung

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Klicken Sie auf **Telefon und andere Geräte**, dann auf **Fernseher und Konsole** und **Konsole oder Fernseher mit Proxy-Einstellung**.
3. Klicken Sie auf **Adresse und Port anzeigen**.
4. Öffnen Sie auf der Konsole die Netzwerkeinstellungen, wählen Sie Ihr Heimnetzwerk, schalten Sie den Proxyserver ein und geben Sie diese Adresse und den Port ein. Lassen Sie Benutzername und Passwort leer.
5. Starten Sie auf der Konsole die Internetprüfung. Der Computer fragt, ob das Gerät Ihnen gehört. Klicken Sie auf **Erlauben**.
6. Starten Sie die Prüfung auf der Konsole noch einmal.

Der Store, Videos und Downloads laufen dann über den Computer. Online-Spiele gehen meistens daran vorbei. Dafür brauchen Sie einen Router. Ist der Computer ausgeschaltet, schalten Sie auch den Proxy auf der Konsole aus, sonst hat sie kein Internet.

## Über ein Android-Handy

Auf einem Android TV oder einer TV-Box installieren Sie Workbench VPN direkt auf dem Fernseher. Für eine PlayStation, Switch, einen anderen Fernseher oder ein Tablet im selben WLAN oder über den Hotspot des Handys kann das Handy seine VPN-Verbindung teilen:

1. Verbinden Sie Workbench VPN auf dem Handy über einen Server. Der direkte Modus ohne Server lässt sich nicht teilen.
2. Öffnen Sie **VPN mit einem Fernseher teilen** und schalten Sie das Teilen ein. Die Seite zeigt eine lokale Adresse und einen Port.
3. Öffnen Sie auf dem Fernseher, der Konsole oder dem Tablet die Netzwerkeinstellungen. Verbinden Sie das Gerät mit demselben WLAN oder Hotspot, wählen Sie einen manuellen Proxy und geben Sie diese Adresse und den Port ein. Lassen Sie Anmeldung und Passwort leer.
4. Sobald sich das Gerät verbindet, fragt das Handy, ob es Ihnen gehört. Tippen Sie auf **Ja, zulassen**. Das Gerät ist nur für diese Sitzung zugelassen.

Der Store, Videos und Downloads laufen über das Handy. Online-Spiele und Apps, die den Geräte-Proxy ignorieren, laufen daran vorbei. Wenn die VPN-Verbindung oder das WLAN abbricht, wird das Teilen automatisch beendet. Sie können jedes zugelassene Gerät jederzeit trennen. Schalten Sie danach den Proxy auf dem Fernseher oder der Konsole aus, damit das Internet dort wieder funktioniert.

## Ein anderer Fernseher oder eine Xbox

- Verbinden Sie den Computer über ein HDMI-Kabel mit dem Fernseher und öffnen Sie das Video auf dem Computer.
- Die Übertragungstaste im Video hilft nicht: Der Fernseher lädt das Video dann selbst und umgeht das VPN. Übertragen Sie stattdessen den ganzen Bildschirm.
- Eine Xbox hat keine Proxy-Einstellung. Hier hilft nur ein Router.

## Für Erfahrene: ein Router

Der Router braucht [einen eigenen Server](i-have-a-key.de.md). Kostenlose Server fallen oft aus. Dann wäre das ganze Zuhause offline. Unter **Telefon und andere Geräte → Router** erstellt die App eine Konfigurationsdatei für einen Router mit WireGuard oder OpenClash und erklärt die nächsten Schritte.

## Wenn es nicht geklappt hat

- **Der Computer fragt nicht nach.** Die Konsole muss im selben Heimnetzwerk sein. In einem Gastnetzwerk sind Geräte voneinander getrennt. Fragt der Computer nach eingehenden Verbindungen, erlauben Sie diese.
- **Es ging erst und dann nicht mehr.** Der Router hat dem Computer eine andere Adresse zugewiesen. Die Seite zeigt die neue Adresse. Tragen Sie sie auf der Konsole ein.

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
