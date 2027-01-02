---
layout: guide
lang: de
title: "Fernseher, Konsole oder Router"
description: "Nutzen Sie das VPN auf einem Fernseher, einer PlayStation, einer Switch, einer Xbox, einem Apple TV oder im ganzen Zuhause."
entrance: open
order: 16
---

# Fernseher, Konsole oder Router

[English](tv-console-router.md)

Auf einer Konsole oder einem Fernseher lässt sich nicht immer ein VPN installieren. Ein Proxy ist eine Adresse Ihres Handys oder Computers, über die Webverkehr durch das VPN geleitet wird. Ihr Computer, Ihr Android-Handy oder Ihr Router kann helfen. Suchen Sie Ihr Gerät.

| Gerät | Was hilft | Muss der Computer eingeschaltet bleiben? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.de.md), [Nintendo Switch und Switch 2](nintendo-switch.de.md), Fernseher mit Proxy-Einstellung | Eine Adresse und ein Port von einem Android-Handy oder Computer | Ja (oder ein Handy) |
| [Ein Android-Handy älter als 8](#old-phone) | Eine Adresse und ein Port von einem Computer | Ja |
| [Android TV, Google TV, TV-Boxen, Fire TV](android-tv.de.md) | Unsere App direkt auf dem Fernseher | Nein |
| [Xbox (Series X, Series S, One)](xbox.de.md) | Temporäres WLAN auf Knopfdruck unter Windows 11 24H2+, ein Windows-Hotspot oder Ethernet-Kabel, ein Router oder ein [kabelgebundenes Linux-Gateway](home-gateway.de.md) | Ja, oder ein Router / Linux |
| [Apple TV (tvOS)](apple-tv.de.md) | Eine kostenlose App-Store-App (tvOS 17+), ein [kabelgebundenes Linux-Gateway](home-gateway.de.md), ein Router, AirPlay mit Übertragung des ganzen Bildschirms oder ein HDMI-Kabel | Nein (App/Router) / Linux |
| [Fernseher ohne Android (Samsung, LG)](tv-samsung-lg.de.md) | Ein HDMI-Kabel, Übertragung des ganzen Bildschirms, ein Router oder ein [kabelgebundenes Linux-Gateway](home-gateway.de.md) (Proxy nur bei seltenen Modellen) | Ja, oder ein Router / Linux |
| Alle Geräte zu Hause | Ein Router und ein eigener Server oder ein [kabelgebundenes Linux-Gateway](home-gateway.de.md) | Nein (Router) / Linux |

Kurzanleitungen nach Gerät: [PlayStation](playstation.de.md) · [Nintendo Switch](nintendo-switch.de.md) · [Xbox](xbox.de.md) · [Apple TV](apple-tv.de.md) · [Android TV, Fire TV, Apple TV, Samsung und LG](android-tv.de.md) · [VPN für das ganze Zuhause](home-gateway.de.md) · [Welcher Weg passt zu meinem Fernseher](tv-brands.de.md) · [Fire TV Stick](fire-tv.de.md) · [Samsung und LG](tv-samsung-lg.de.md).

## PlayStation, Nintendo Switch, Fernseher mit Proxy-Einstellung (über einen Computer)

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Klicken Sie auf **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden**, dann auf **Fernseher und Konsole** und **Konsole oder Fernseher mit Proxy-Einstellung**.
3. Klicken Sie auf **Adresse und Port anzeigen**. Auf dieser Seite werden **Adresse** und **Port** angezeigt (meist Port `8888`, `8080` oder `3128`). In einem öffentlichen WLAN ohne Passwort fragt die App vorher nach, weil auch Fremde dieses Netz nutzen.
4. Öffnen Sie auf der Konsole oder dem Fernseher die Netzwerkeinstellungen, wählen Sie Ihr Heimnetzwerk, schalten Sie den Proxyserver ein und geben Sie diese Adresse und den Port ein. Lassen Sie Namen und Passwort leer.
5. Starten Sie auf der Konsole die Internetprüfung. Beim ersten Mal kann sie fehlschlagen. Der Computer fragt, ob das Gerät Ihnen gehört: Klicken Sie auf **Ja, erlauben**.
6. Starten Sie die Prüfung auf der Konsole noch einmal.

Neben dem Gerät zeigt der Computer **Funktioniert über diesen Computer.** an. Bis zu 8 Geräte können gleichzeitig darauf zugreifen. Im selben Heimnetz bleibt der Zugriff nach einem Neustart gespeichert. Klicken Sie neben einem Gerät auf **Entfernen** oder auf **Für alle ausschalten**, um den Zugriff zu beenden. Die Geräte erreichen nur das Internet, niemals den Computer selbst oder den Rest Ihres Heimnetzwerks.

Der Store, Videos und Downloads laufen dann über den Computer. Online-Spiele umgehen meistens einen Proxy. Dafür brauchen Sie einen Router. Ist der Computer ausgeschaltet, schalten Sie auch den Proxy auf der Konsole aus, sonst hat sie kein Internet.

<a id="old-phone"></a>

## Ein Android-Handy älter als 8

1. Folgen Sie den Schritten 1 bis 3 oben am Computer, um **Adresse** und **Port** zu erhalten.
2. Öffnen Sie auf dem Handy **Einstellungen → WLAN** (oder **Netzwerk & Internet → WLAN**). Tippen und halten Sie Ihr Heim-WLAN oder tippen Sie auf dessen Einstellungssymbol und wählen Sie **Netzwerk ändern**.
3. Öffnen Sie **Erweiterte Optionen**, stellen Sie **Proxy** auf **Manuell**, geben Sie **Adresse** und **Port** vom Computer ein und tippen Sie auf **Speichern**.
4. Öffnen Sie eine Seite im Browser auf dem Handy. Beim ersten Mal kann sie fehlschlagen. Klicken Sie am Computer auf **Ja, erlauben** und laden Sie die Seite auf dem Handy neu.

Manche Apps ignorieren den WLAN-Proxy und umgehen den Computer. Wenn der Computer ausgeschaltet ist oder Sie das Haus verlassen, stellen Sie **Proxy** in denselben WLAN-Einstellungen wieder auf **Kein Proxy**, sonst hat das Handy in diesem Netz kein Internet.

## Über ein Android-Handy

Auf einem Android TV, Google TV oder einer TV-Box installieren Sie Workbench VPN direkt auf dem Fernseher. Für eine PlayStation, Switch, einen anderen Fernseher mit Proxy-Menü oder ein Tablet im selben WLAN oder über den Hotspot des Handys kann das Handy sein VPN teilen ([warum ein normaler Hotspot das VPN umgeht](android-hotspot-vpn.de.md)):

1. Verbinden Sie Workbench VPN auf dem Handy über einen Server. Der direkte Modus ohne Server lässt sich nicht teilen.
2. Tippen Sie auf der Startseite auf **VPN mit dem Fernseher teilen** (oder öffnen Sie **Mehr → VPN teilen**) und tippen Sie auf **Teilen einschalten**. Auf der Seite werden **Adresse** und **Port** angezeigt (meist Port `8899`).
3. Öffnen Sie auf dem Fernseher, der Konsole oder dem Tablet die Netzwerkeinstellungen. Verbinden Sie das Gerät mit demselben WLAN oder Hotspot, wählen Sie einen manuellen Proxy und geben Sie diese Adresse und den Port ein. Lassen Sie Anmeldung und Passwort leer.
4. Sobald sich das Gerät verbindet, fragt das Handy, ob es Ihnen gehört. Tippen Sie auf **Ja, zulassen**. Das Gerät erscheint unter **Zugelassene Geräte** und bleibt nur für diese Sitzung zugelassen.

Mit einer Proxy-Einstellung auf einem Fernseher oder einer Konsole laufen Store, Videos und Downloads über das Handy (nur TCP). Online-Spiele und Apps, die den Geräte-Proxy ignorieren, umgehen ihn. Wenn das VPN oder WLAN ausfällt, wird das Teilen automatisch beendet. Sie können jederzeit neben einem zugelassenen Gerät auf **Trennen** oder auf **Teilen ausschalten** tippen. Schalten Sie danach den Proxy auf dem Fernseher oder der Konsole aus, damit das Gerät wieder Internet hat.

## Das VPN per QR-Code mit jedem Gerät teilen

1. Öffnen Sie auf dem Android-Handy mit einer funktionierenden VPN-Verbindung über einen Server **VPN teilen** und schalten Sie das Teilen ein. Das Handy zeigt einen QR-Code sowie die lokale Adresse und den Port.
2. Verbinden Sie das andere Gerät mit demselben WLAN oder dem Hotspot des Handys.
3. Richten Sie auf einem Handy oder Tablet die Kamera auf den QR-Code. Daraufhin öffnet sich eine Seite mit den passenden Schritten für dieses Gerät sowie Schaltflächen zum Kopieren von Adresse und Port. Ein Computer, Fernseher oder eine Konsole hat keine Kamera. Geben Sie dort die Adresse und den Port ein, die auf dem Handy angezeigt werden.
   - **iPhone und iPad:** Folgen Sie den Schritten **Einstellungen → WLAN → i → Proxy konfigurieren → Automatisch** und verwenden Sie die auf der Seite angezeigte Adresse `/proxy.pac`. Sie können auch einen manuellen Proxy einrichten.
   - **Ein anderes Android-Handy:** Laden Sie bei Bedarf Workbench VPN direkt vom ersten Handy herunter. Tippen Sie dann auf **Über dieses Handy verbinden**, um dieses Handy als Server hinzuzufügen und die Verbindung herzustellen. Anrufe und Online-Spiele funktionieren ebenfalls über das erste Handy, wenn sein aktueller Server UDP unterstützt. Schritte für einen manuellen WLAN-Proxy werden ebenfalls angezeigt.
   - **Windows, macOS und Linux:** Verwenden Sie in den Systemeinstellungen für den Proxy die Adresse des automatischen Konfigurationsskripts (`/proxy.pac`) oder richten Sie einen manuellen Proxy ein.
   - **ChromeOS, Fernseher und Konsolenbrowser:** Geben Sie Adresse und Port manuell ein und lassen Sie Anmeldung und Passwort leer.
4. Sobald das andere Gerät den Proxy tatsächlich nutzt, fragt das erste Handy, ob das Gerät Ihnen gehört. Das Öffnen der Einrichtungsseite oder von `/proxy.pac` löst diese Frage nicht aus. Tippen Sie für diese Sitzung einmal auf **Ja, zulassen**.

Die Datei `/proxy.pac` leitet öffentliche Websites über das Handy, ohne auf eine direkte Verbindung auszuweichen. Nur Adressen im Heimnetz bleiben direkt erreichbar. Über einen Proxy laufen Browser, Videos und Downloads über das Handy. Die meisten Online-Spiele und manche Apps ignorieren einen Proxy und umgehen ihn. Ein anderes Android-Handy mit Workbench VPN leitet alle Apps über das erste Handy, einschließlich UDP-Anrufen und Spielen, wenn der Server UDP unterstützt. Wenn Sie das Teilen beenden, schalten Sie den Proxy auf dem anderen Gerät aus, damit es wieder Internet hat.

## Apple TV, Samsung, LG oder Xbox

- **Xbox (Series X|S, One):** Es gibt keine Proxy-Einstellung. Nutzen Sie in Proxy Workbench unter Windows 11 24H2+ die Schaltfläche **VPN über WLAN teilen** (unter **Fernseher und Konsole**, als Administrator starten, auf der Konsole manuelles DNS `1.1.1.1` / `1.0.0.1` eintragen), einen mobilen Windows-Hotspot mit **Ganzer Computer**, ein Ethernet-Kabel mit der Windows-Internetverbindungsfreigabe oder einen Router. Siehe [Xbox](xbox.de.md).
- **Apple TV (tvOS):** Auf handelsüblichen Geräten gibt es in den WLAN-Einstellungen kein Menü für einen manuellen Proxy (nur Konfigurationsprofile über MDM). Siehe [Apple TV über ein VPN](apple-tv.de.md) für kostenlose App-Store-Apps (tvOS 17+), das Linux-Heim-Gateway, AirPlay mit Übertragung des ganzen Bildschirms, ein HDMI-Kabel oder einen Router.
- **Samsung (Tizen) und LG (webOS):** Auf handelsüblichen Geräten gibt es normalerweise kein Proxy-Menü (nur IP und DNS). Verbinden Sie einen Computer per HDMI-Kabel und übertragen Sie den ganzen Bildschirm.
- Die Cast- oder AirPlay-Schaltfläche in einem Videoplayer hilft nicht: Der Fernseher lädt das Video selbst und umgeht dabei das VPN. Übertragen Sie stattdessen den ganzen Bildschirm (manche kostenpflichtigen Dienste verbieten die Übertragung).

## Für Erfahrene: ein Router

Der Router braucht [einen eigenen Server](i-have-a-key.de.md). Kostenlose Server fallen oft aus. Dann wäre das ganze Zuhause offline. Unter **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Router** erstellt die App eine Datei für einen Router mit WireGuard oder OpenClash und erklärt, was damit zu tun ist.

## Wenn es nicht geklappt hat

- **Das Handy oder der Computer fragt nicht nach.** Die Konsole muss sich im selben Heimnetzwerk befinden. In einem Gastnetzwerk sind Geräte voneinander getrennt. Fragt die Firewall des Computers nach eingehenden Verbindungen, erlauben Sie diese.
- **Es ging erst und dann nicht mehr.** Der Router hat dem Computer oder Handy möglicherweise eine andere Adresse zugewiesen, oder das Teilen vom Handy wurde beendet. Die Seite zeigt die aktuelle Adresse: Geben Sie sie auf der Konsole erneut ein.
- **Nach dem Beenden gibt es kein Internet.** Schalten Sie den Proxy in den Netzwerkeinstellungen der Konsole oder des Fernsehers aus.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
