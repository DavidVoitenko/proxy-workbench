---
layout: guide
lang: de
title: "Home Assistant als VPN-Proxy"
description: "Erstellen Sie eine lokale Home-Assistant-App und verbinden Sie ein Gerät mit HTTP- oder SOCKS5-Proxy-Einstellungen mit Ihrem eigenen VLESS-Server."
entrance: open
order: 34.2
---

# Home Assistant als VPN-Proxy

[English](home-assistant-vpn.md)

Nutzen Sie dies auf Home Assistant OS mit Supervisor auf einem 64-Bit-Computer mit Intel, AMD oder ARM. Das Gerät oder die App braucht Felder für Proxy, Benutzername und Passwort. Nur Anfragen an diesen Proxy laufen darüber. Andere Apps, DNS und UDP können weiterhin direkt ins Netz gehen. Wenn Ihr Fernseher nur Felder für Gateway und DNS hat, nutzen Sie das [kabelgebundene Linux-Gateway](home-gateway.de.md).

Diese lokale App nutzt dasselbe Container-Image wie das Gateway. Supervisor gibt ihr ein internes Netz. Die Routen und DNS von Home Assistant bleiben unverändert. Das [Überwachungspanel](../automation/home-assistant.md) ist eine eigene App.

## Lokal installieren

1. Führen Sie auf einem Computer mit installiertem Proxy Workbench folgenden Befehl in einem beschreibbaren Ordner aus. Wählen Sie einen neuen Ordnernamen.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Kopieren Sie den gesamten Ordner samt `.dockerignore` und `translations` nach `/local_apps/pw_home` (früher `/addons/pw_home`) auf Home Assistant, zum Beispiel über Samba. Legen Sie keine Schlüssel in diesen Ordner.
3. Öffnen Sie **Einstellungen → Apps → App Store** (früher **Add-ons**). Prüfen Sie im Menü auf Updates, suchen Sie unter den lokalen Apps nach **Proxy Workbench Home** und wählen Sie **Installieren**. Für das Erstellen wird das veröffentlichte Image Ihrer Version benötigt. Siehe die [Supervisor-Anleitung](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Öffnen Sie **Konfiguration**. Fügen Sie bei `server` einen persönlichen VLESS-Link mit TLS oder Reality ein. Setzen Sie `password` auf ein neues zufälliges Passwort aus 12 bis 255 druckbaren ASCII-Zeichen ohne Leerzeichen. Schützen Sie den Zugriff auf Einstellungen und Backups. Beide enthalten diese geheimen Angaben.
5. Nur in einem vertrauenswürdigen Heimnetz: Setzen Sie den Host-Port für `7890/tcp` auf `7890`, sofern er frei ist. Setzen Sie `enabled` auf true, speichern Sie und klicken Sie auf **Starten**. Die App startet manuell. Bei jedem Start lädt sie die VPN-Komponente in einen frischen temporären Ordner.

## Eine App verbinden und prüfen

Wählen Sie im Client HTTP-Proxy oder SOCKS5. Nutzen Sie die lokale Adresse von Home Assistant, Ihren gewählten Port, den Benutzernamen `workbench` und Ihr neues Passwort. Wählen Sie bei SOCKS5 Remote-DNS, falls verfügbar. Das Passwort läuft unverschlüsselt durch das Heimnetz. Halten Sie den Port zum Internet hin geschlossen. Schalten Sie im Client den automatischen Wechsel auf eine direkte Verbindung aus.

[Prüfen Sie die Adresse](check-connection.de.md) in dieser App. Stoppen Sie die Home-Assistant-App und öffnen Sie eine neue Seite. Wenn sie lädt, prüfen Sie, ob Ihr Client auf eine direkte Verbindung umschaltet.

## Rückgängig machen

Stellen Sie die vorherigen Proxy-Einstellungen des Clients wieder her. Stoppen Sie die App, schalten Sie `enabled` aus, leeren Sie den Host-Port und speichern Sie. Entfernen Sie die geheimen Angaben oder deinstallieren Sie die App, wenn Sie sie nicht mehr brauchen.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
