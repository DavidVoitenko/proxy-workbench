---
layout: guide
lang: de
title: "VPN auf dem iPhone automatisch starten: fremdes WLAN und gewählte Apps"
description: "Erstellen Sie in Kurzbefehlen eine VPN-Taste und verbinden Sie sich automatisch beim Öffnen einer App oder in einem fremden WLAN."
entrance: open
order: 14.1
---

# VPN auf dem iPhone automatisch starten: fremdes WLAN und gewählte Apps

[English](iphone-auto-vpn.md)

Richten Sie auf dem iPhone oder iPad zuerst [sing-box](iphone-auto-switch.de.md) oder [Ihr eigenes IKEv2-Profil](iphone-built-in-vpn.de.md) ein. Verbinden Sie sich einmal manuell, erlauben Sie die VPN-Konfiguration und prüfen Sie, ob sie unter **Einstellungen → VPN** erscheint. Das WLAN-Proxy-Profil legt keine VPN-Verbindung an.

## Eine Taste zum Verbinden oder Umschalten

1. Öffnen Sie **Kurzbefehle**, tippen Sie auf **+**, suchen Sie nach **VPN** und wählen Sie **VPN festlegen**. Diese Systemaktion gibt es ab iOS 16.4. Wählen Sie **Verbinden** und die gespeicherte VPN-Verbindung. Nutzen Sie für automatische Starts **Verbinden**, damit das VPN bei einem zweiten Aufruf eingeschaltet bleibt.
2. Nennen Sie den Kurzbefehl „VPN starten“. Tippen Sie auf die Wiedergabetaste und prüfen Sie den VPN-Status in den **Einstellungen**. Fehlt die App in der Liste, öffnen Sie sie und starten Sie die Verbindung einmal. Bei [Karing](https://apps.apple.com/app/id6472431552) können Sie auch die eigene Aktion der App auf **ON** stellen.
3. Für einen Start mit einem Tippen öffnen Sie das Menü des Kurzbefehls und wählen **Zum Home-Bildschirm**. Für einen manuellen Schalter duplizieren Sie den Kurzbefehl und wählen **Umschalten** statt **Verbinden**. Ein zweites Tippen trennt die Verbindung und zeigt Ihre eigene IP-Adresse wieder. Halten Sie diese Taste von den Automationen getrennt.
4. Um zu einem anderen gespeicherten VPN zu wechseln, duplizieren Sie „VPN starten“ und wählen die andere Konfiguration. Um den Server innerhalb von sing-box zu wechseln, wählen Sie ein Profil in der App. Das automatische Profil kann die Server selbst wechseln.

## Wenn eine App geöffnet wird

1. Öffnen Sie **Kurzbefehle → Automation**, tippen Sie auf **+**, wählen Sie **App** und markieren Sie eine oder mehrere Apps.
2. Wählen Sie **Wird geöffnet** und, falls angeboten, **Sofort ausführen**. Tippen Sie auf **Weiter** und wählen Sie „VPN starten“. Erscheint eine leere Automation, fügen Sie **Kurzbefehl ausführen** hinzu und wählen Sie „VPN starten“.
3. Speichern Sie, öffnen Sie eine der gewählten Apps und prüfen Sie **Einstellungen → VPN**. Dadurch wird das VPN für das ganze Gerät gestartet. Das Verbinden kann einen Moment dauern – schalten Sie es also vor dem Öffnen der App ein, wenn schon die erste Anfrage über das VPN laufen soll.

## In einem fremden WLAN

1. Öffnen Sie **Kurzbefehle → Automation**, tippen Sie auf **+**, wählen Sie **WLAN**, dann das Verbinden mit einem Netzwerk und **Beliebiges Netzwerk**. Wählen Sie, falls verfügbar, **Sofort ausführen**.
2. Öffnen Sie **Neue leere Automation** und fügen Sie **Netzwerkdetails abrufen** hinzu. Wählen Sie **WLAN** und **Netzwerkname**. Erlauben Sie den Zugriff, wenn danach gefragt wird, damit der Kurzbefehl den Namen lesen kann.
3. Fügen Sie **Wenn** hinzu. Ist **Netzwerkname** genau der Name Ihres Heim-WLANs, nutzen Sie **Diesen Kurzbefehl stoppen**. Fügen Sie unter **Sonst** **Kurzbefehl ausführen → „VPN starten“** hinzu und speichern Sie. So bleibt eine bestehende Verbindung zu Hause unverändert. Wenn Sie das VPN auch zu Hause nutzen möchten, starten Sie „VPN starten“ ohne diese Bedingung bei jedem WLAN-Beitritt.
4. Testen Sie es in einem anderen Netzwerk, dem Sie vertrauen. Ein Netzwerkname kann kopiert werden. Fehlt die Option **Beliebiges Netzwerk**, wählen Sie bestimmte Netzwerke aus oder starten Sie das VPN beim Verlassen Ihres Heimnetzwerks. Auf älteren iOS-Versionen müssen Sie jede Ausführung möglicherweise einzeln bestätigen.

[Apples Anleitung zu Automations-Auslösern](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Bei Bedarf verbinden](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Wieder ausschalten

Öffnen Sie **Kurzbefehle → Automation**, wählen Sie die Regel aus und deaktivieren Sie sie, oder wischen Sie nach links, um sie zu löschen. Ein laufendes VPN bleibt dabei eingeschaltet. Trennen Sie es in der App oder unter **Einstellungen → VPN**, wenn Sie wieder normal ins Internet möchten. Schaltet sich das VPN von selbst wieder ein, prüfen Sie **Bei Bedarf verbinden** in den VPN-Einstellungen oder [entfernen Sie die Konfiguration](turn-off-vpn.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
