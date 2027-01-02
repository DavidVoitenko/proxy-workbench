---
layout: guide
lang: de
title: "Internet nach einem VPN reparieren"
description: "Finden Sie heraus, was ein ausgeschaltetes oder entferntes VPN unter Windows, macOS oder Linux zurückgelassen hat, setzen Sie Einstellungen mit Ihrer Zustimmung zurück und schlagen Sie Windows-VPN-Fehlercodes nach."
entrance: both
order: 6.5
---

# Internet nach einem VPN reparieren

[English](fix-internet.md)

Sie haben ein VPN ausgeschaltet oder entfernt, und Websites öffnen sich nicht mehr. Ein anderes Programm hat vielleicht einen Proxy oder eine DNS-Adresse zurückgelassen. Wie Sie eine VPN-App zuerst ausschalten oder löschen, steht unter [Beliebiges VPN ausschalten oder entfernen](turn-off-vpn.de.md).

**Die benötigte Karte: Internet nach einem VPN reparieren**

## 1. Ohne Änderungen untersuchen

Öffnen Sie die Karte **Internet nach einem VPN reparieren** und klicken Sie auf **Untersuchen**. Die Prüfung bleibt auf Ihrem Computer, ändert nichts und öffnet keine Websites.

Geprüft werden:
- Systemproxy und automatische Proxy-Auswahl (PAC oder WPAD) unter Windows, macOS und Linux.
- DNS-Adressen, auch solche, die auf `127.0.0.1` verweisen, oder unbrauchbare Adressen, wenn kein DNS-Dienst antwortet.
- Standardwege und Netzwerkadapter, die VPN-Apps zurückgelassen haben.
- Hintergrunddienste bekannter VPN- und Proxy-Tools.
- Proxy-Umgebungsvariablen (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Proxy für Windows-Dienste (WinHTTP) und Windows-DNS-Regeln (NRPT).
- Autostart-Programme und geplante Aufgaben, die den Proxy wieder einschalten können.

Die Programmnamen neben einer Zeile sind Hinweise. Die eigentliche Ursache kann eine andere sein.

## 2. Mit Zustimmung reparieren und rückgängig machen

Nach der Untersuchung zeigt die App eine Liste sicherer Änderungen, die sie durchführen kann. Nichts ist für Sie vorausgewählt.

1. Lesen Sie die Liste und haken Sie nur die Schritte an, die Sie möchten.
2. Klicken Sie auf **Ausgewählte anwenden**. Vor jedem Schritt sichert die App den vorigen Wert in `~/.proxy-workbench/repair/undo.json`.
3. Um Einstellungen zurückzusetzen, klicken Sie auf **Untersuchen**, haken Sie die gespeicherten Schritte an und klicken Sie auf **Rückgängig**.

Eine erneute Prüfung beschädigt gespeicherte Sicherungen nie. Wenn ein anderes Programm eine Einstellung nach Ihrer Sicherung geändert hat, lässt die App Einstellung und Sicherung unverändert.

**Arbeitscomputer oder verwaltetes Gerät.** Wenn Gruppenrichtlinien, MDM-Profile oder NRPT-Regeln vorhanden sind, schaltet die Karte auf reine Untersuchung um. Fragen Sie Ihren Administrator.

**Proxy Workbench selbst.** Wenn eine eigene Verbindung, ein Schutz oder eine Wiederherstellung der App aktiv ist, untersucht die Karte nur, damit sie ihrem eigenen Wiederherstellungsablauf nicht in die Quere kommt. Alles, was Proxy Workbench eingerichtet hat, entfernen Sie unter [Die App entfernen](remove-the-app.de.md).

## 3. Der Proxy schaltet sich von selbst wieder ein

Manche Programme schalten den Systemproxy bei der Anmeldung oder nach einem Zeitplan wieder ein. Die Untersuchung markiert:
- **Windows:** Autostart-Einträge und aktivierte geplante Aufgaben, deren Namen oder Befehle ein VPN oder eine Proxy-Änderung erwähnen (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` oder `reg add`).
- **macOS:** Aktivierte plist-Dateien in `~/Library/LaunchAgents`.
- **Linux:** Aktivierte `.desktop`-Dateien in `~/.config/autostart`.

Zeilen mit dem Hinweis, dass ein Proxy gesetzt wird, bedeuten, dass der Befehl offenbar Proxy-Einstellungen ändert. Öffnen Sie Autostart, Aufgabenplanung, Anmeldeobjekte oder die Autostart-Einstellungen Ihres Desktops, suchen Sie diesen Namen und schalten Sie die automatische Proxy-Einrichtung im Programm aus.

## 4. WSL 2 und Docker

Beide Einstellungen werden getrennt angeboten und erst angewendet, wenn Sie sie anhaken.

- **WSL 2 (Windows 11 Build 22621 oder neuer):** Fügt `dnsTunneling=true` und `autoProxy=true` unter `[wsl2]` in `~/.wslconfig` hinzu und lässt Kommentare, Zeilenenden und andere Abschnitte unverändert. Speichern Sie Ihre Arbeit und starten Sie WSL nach dem Anwenden oder Rückgängigmachen neu.
- **Docker:** Erstellt `~/.proxy-workbench/repair/docker-proxy.list` für `docker run --env-file` mit Verweis auf `http://host.docker.internal:<port>`. Die App öffnet nie Docker-Zugangsdaten. Fügen Sie bei Linux Engine `--add-host=host.docker.internal:host-gateway` hinzu. Wenn Sie `DOCKER_HOST`, `DOCKER_CONTEXT` oder `DOCKER_CONFIG` gesetzt haben, prüfen Sie diese Einstellungen direkt in Docker.

## 5. Windows-VPN-Fehlercodes

Geben Sie einen Code im Feld **Windows-VPN-Fehlercode** in der Reparaturkarte ein oder führen Sie diesen Offline-Befehl aus:

```sh
proxy-workbench diagnose vpn-error 809
```

Unterstützte Codes:

- **628:** Der Server hat die Verbindung beendet. Öffnen Sie **Einstellungen → Netzwerk und Internet → VPN**. Wählen Sie die Verbindung, prüfen Sie Adresse und VPN-Typ bei Ihrem Anbieter und versuchen Sie es erneut.
- **691:** Die Anmeldung wurde abgelehnt. Wählen Sie unter VPN die Verbindung → **Erweiterte Optionen** → **Anmeldeinformationen löschen**. Geben Sie Ihre Daten erneut ein. Wenn der Fehler bleibt, prüfen Sie den Zugang mit Ihrem Administrator.
- **720:** Die Aushandlung des Netzwerkprotokolls ist fehlgeschlagen. Drücken Sie Win+R, geben Sie `ncpa.cpl` ein und öffnen Sie die VPN-Eigenschaften → **Netzwerk**. Prüfen Sie, ob das vom Anbieter verlangte Protokoll IPv4 oder IPv6 aktiviert ist.
- **789:** Die L2TP/IPsec-Sicherheitsprüfung ist fehlgeschlagen. Öffnen Sie die VPN-Eigenschaften → **Sicherheit** → **Erweiterte Einstellungen**. Prüfen Sie Anmeldemethode, Zertifikat oder vorinstallierten Schlüssel mit Ihrem Administrator.
- **806:** Der Server hat geantwortet, aber der Tunnel wurde nicht aufgebaut. Bei PPTP bitten Sie den Administrator, GRE (Protokoll 47) zu prüfen. Wählen Sie in den VPN-Einstellungen einen anderen Typ, falls Ihr Anbieter ihn unterstützt.
- **809:** Der VPN-Server hat nicht rechtzeitig geantwortet. Öffnen Sie VPN → **Erweiterte Optionen** → **Bearbeiten** und prüfen Sie die Adresse. Bei IPsec bitten Sie den Administrator, die UDP-Ports 500 und 4500 zu prüfen.
- **868:** DNS konnte den Servernamen nicht auflösen. Öffnen Sie VPN → **Erweiterte Optionen** → **Bearbeiten** und prüfen Sie den Namen. Wenn er stimmt, klicken Sie in der Reparaturkarte auf **Untersuchen** und prüfen Sie DNS.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
