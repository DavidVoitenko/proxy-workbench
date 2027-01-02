---
layout: guide
lang: de
title: "Beliebiges VPN ausschalten oder entfernen"
description: "Schalten Sie ein VPN auf iPhone, Android, Windows oder Mac aus oder löschen Sie es, und stellen Sie die Internetverbindung wieder her, falls sie nicht mehr geht."
entrance: both
order: 6
---

# Beliebiges VPN ausschalten oder entfernen

[English](turn-off-vpn.md)

Beim Ausschalten bleibt ein VPN auf dem Gerät. Beim Entfernen wird es gelöscht. Ein bezahltes Abo läuft in beiden Fällen weiter: [So kündigen Sie es](cancel-vpn-subscription.de.md). Gehört das Gerät Ihrer Arbeitsstelle oder Schule? Fragen Sie zuerst die zuständigen Personen.

## iPhone und iPad

1. Öffnen Sie **Einstellungen → Allgemein → VPN & Geräteverwaltung**.
2. Um ein VPN auszuschalten, trennen Sie es dort.
3. Um es zu entfernen, tippen Sie auf das „i“ daneben, dann auf **VPN löschen**, und bestätigen Sie ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Löschen Sie auch die VPN-App: Halten Sie ihr Symbol gedrückt, wählen Sie **App entfernen** und löschen Sie sie ([Apple](https://support.apple.com/en-us/101550)).

## Das VPN auf dem iPhone schaltet sich von selbst wieder ein

- **Bei Bedarf verbinden.** Tippen Sie auf das „i“ neben dem VPN. Wenn Sie **Bei Bedarf verbinden** sehen, schalten Sie es aus.
- **Die App.** Eine VPN-App kann das VPN erneut hinzufügen. Schalten Sie dort die automatische Verbindung aus oder löschen Sie die App.
- **Ein Profil.** Tippen Sie unter **Einstellungen → Allgemein → VPN & Geräteverwaltung** auf ein unerwünschtes Profil, dann auf **Profil entfernen**, und starten Sie das iPhone neu. Die Einstellungen und Apps, die mit dem Profil kamen, werden ebenfalls entfernt ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Öffnen Sie **Einstellungen → Netzwerk & Internet → VPN**. Die Bezeichnungen unterscheiden sich je nach Handy: Wenn Sie es nicht finden, suchen Sie in den Einstellungen nach „VPN“.
2. Tippen Sie auf das Zahnrad neben dem VPN. Schalten Sie das VPN aus. Ist **Immer aktives VPN** eingeschaltet? Schalten Sie es ebenfalls aus.
3. Um es zu entfernen, tippen Sie auf **Entfernen** ([Google](https://support.google.com/android/answer/9089766)).
4. Kam es mit einer App? Tippen Sie in **Google Play** auf Ihr Profilbild, dann auf **Apps und Gerät verwalten**, **Verwalten**, wählen Sie die App aus und tippen Sie auf **Deinstallieren** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Um es auszuschalten, wählen Sie das Netzwerksymbol in der Taskleiste und schalten Sie das VPN aus. Dieselben VPNs finden Sie unter **Einstellungen → Netzwerk und Internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Ein VPN mit eigenem Programm: Öffnen Sie **Einstellungen → Apps → Installierte Apps**, suchen Sie es, klicken Sie auf die drei Punkte und auf **Deinstallieren** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Eine Verbindung, die von Hand in Windows hinzugefügt wurde, lässt sich in PowerShell entfernen: `Get-VpnConnection` zeigt die Namen, `Remove-VpnConnection -Name "the name"` entfernt eine ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Öffnen Sie **Systemeinstellungen** und klicken Sie links auf **VPN**. Schalten Sie den Schalter auf Aus.
2. Um es zu entfernen, klicken Sie auf das „i“ daneben und dann auf **Konfiguration entfernen** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Bei Bedarf verbinden** finden Sie auf derselben Seite: Schalten Sie es aus, falls das VPN wiederkommt.
3. Ein Profil: **Systemeinstellungen → Allgemein → Geräteverwaltung**, wählen Sie es aus und entfernen Sie es ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Die App: Starten Sie ihr Deinstallationsprogramm, falls vorhanden, oder ziehen Sie sie aus **Programme** in den Papierkorb ([Apple](https://support.apple.com/en-us/102610)).

## Kein Internet nach einem VPN

Ein VPN kann eine Proxy- oder DNS-Einstellung zurücklassen. Starten Sie den Computer zuerst neu und schauen Sie dann hier. Auf einem Arbeitscomputer können diese Einstellungen absichtlich so gesetzt sein.

- **Windows, Proxy.** **Einstellungen → Netzwerk und Internet → Proxy**: Klicken Sie neben **Proxyserver verwenden** auf **Einrichten**, schalten Sie die Option aus und klicken Sie auf **Speichern**. Machen Sie dasselbe bei **Skript für die automatische Einrichtung verwenden** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Einstellungen → Netzwerk und Internet → WLAN** oder **Ethernet**, öffnen Sie Ihr Netzwerk, klicken Sie neben **IP-Zuweisung** auf **Bearbeiten**, wählen Sie **Automatisch (DHCP)** und klicken Sie auf **Speichern** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Notieren Sie sich zuerst die alten Werte.
- **Mac, Proxy.** **Systemeinstellungen → Netzwerk**, Ihre Verbindung, **Details → Proxys**: Schalten Sie die Proxys aus, die Sie nicht eingerichtet haben, und klicken Sie auf **OK**.
- **Mac, DNS.** Ebenfalls unter **Details**, dann **DNS**: Wählen Sie einen Server aus, den Sie nicht hinzugefügt haben, und klicken Sie auf die Minus-Schaltfläche (−) ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Wenn das VPN Proxy Workbench war

- **Trennen** stellt die Interneteinstellungen wieder her, die die App geändert hat.
- Starten Sie die App nach einem Absturz erneut. Wenn sie meldet, dass die Einstellungen noch nicht zurückgesetzt wurden, klicken Sie auf **Details** und dann auf **Einstellungen wiederherstellen**.
- Haben Sie verschlüsseltes DNS für den ganzen Computer eingeschaltet? Klicken Sie auf **Vorige Einstellungen wiederherstellen**.
- Um alles zu entfernen, folgen Sie [Die App entfernen](remove-the-app.de.md).

Die App macht nur ihre eigenen Änderungen rückgängig. Was ein anderes VPN zurückgelassen hat, entfernen Sie wie oben von Hand.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
