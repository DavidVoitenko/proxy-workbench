---
layout: guide
lang: de
title: "Steam Deck: erstes Update und VPN im Spielmodus"
description: "Aktualisieren Sie ein neues Steam Deck über ein VPN-Netz und lassen Sie ein WireGuard-VPN im Spielmodus aktiv, ohne SteamOS zu ändern."
entrance: open
order: 19.5
---

# Steam Deck: erstes Update und VPN im Spielmodus

[English](steam-deck.md)

Ein neues Steam Deck kann sein erstes Update in einem eingeschränkten Netz nicht laden oder Ihr VPN bricht ab, sobald Sie in den Spielmodus zurückwechseln.

## Erster Start und Update

Der Einrichtungsbildschirm hat kein Proxy-Feld, und ein normaler Android-Hotspot umgeht das VPN. Verbinden Sie das Steam Deck mit einem Netz, das bereits ein VPN führt:

- Ein [Router mit eigenem Server](home-router.de.md) oder ein [Heim-Gateway unter Linux](home-gateway.de.md).
- Ein Windows-Computer mit Proxy Workbench, eingeschaltetem **Ganzer Computer** und aktivierter Internetfreigabe für den Hotspot (siehe [Xbox](xbox.de.md)).

Laut [Valves Anleitung](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) werden LCD-Modelle im Akku-Lagermodus geliefert: Schließen Sie kurz das Ladegerät an, bevor Sie das Deck einschalten.

## VPN im Spielmodus

Wenn Sie ein WireGuard-Profil im Desktop-Modus hinzufügen, bleibt es in NetworkManager, ohne schreibgeschützte SteamOS-Systemdateien zu ändern ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Drücken Sie STEAM → Ein/Aus → Zum Desktop wechseln (das rechte Trackpad bewegt die Maus; STEAM + X öffnet die Tastatur).
2. Speichern Sie eine WireGuard-`.conf`-Datei für [Ihren eigenen Server](i-have-a-key.de.md) und kopieren Sie sie auf das Steam Deck.
3. Öffnen Sie Systemeinstellungen → Verbindungen (oder Netzwerk) → + → VPN-Verbindung importieren, wählen Sie die `.conf`-Datei und speichern Sie.
4. Klicken Sie bei der neuen VPN-Verbindung auf Verbinden und prüfen Sie im Browser, ob sich eine Website öffnet.
5. Doppelklicken Sie auf dem Desktop auf Return to Gaming Mode. Prüfen Sie nach dem Wechsel, ob das VPN noch aktiv ist. Verlassen Sie sich nicht darauf, dass es den Ruhemodus oder einen Neustart übersteht. Zum Ausschalten wechseln Sie zurück in den Desktop-Modus und trennen die Verbindung.

Ohne eigenen Server können Sie in den Netzwerkeinstellungen des Desktop-Modus einen manuellen HTTP/HTTPS-Proxy mit **Adresse** und **Port** aus [Android VPN teilen](share-from-phone.de.md) oder vom Computer eintragen. Nur Programme, die diesen Proxy nutzen, senden TCP-Verkehr darüber. Online-Spiele über UDP können Ihre Adresse zeigen.

## Wenn es nicht geklappt hat

- Das VPN ist nach dem Ruhemodus oder einem Update verschwunden. Wechseln Sie in den Desktop-Modus und verbinden Sie das gespeicherte WireGuard-Profil erneut. Installieren Sie keine VPN-Tools über `pacman`, da SteamOS-Updates Systemänderungen löschen.
- Kein Internet nach dem Beenden der Freigabe. Schalten Sie den manuellen Proxy in den Netzwerkeinstellungen des Desktop-Modus aus.
- Das erste Update hängt. Versuchen Sie einen Ethernet-Adapter an einem Router mit VPN oder einen näheren Server.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
