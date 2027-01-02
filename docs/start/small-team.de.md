---
layout: guide
lang: de
title: "Kleines Büro, ausscheidende Mitarbeitende und Kundenprofile"
description: "Teilen Sie den Zugang für bis zu zehn Personen, sperren Sie ihn beim Ausscheiden und trennen Sie Kundenkonten."
entrance: expert
order: 34
---

# Kleines Büro, ausscheidende Mitarbeitende und Kundenprofile

[English](small-team.md)

Sie leiten ein kleines Team oder eine Agentur und möchten bis zu zehn Personen einladen, beim Ausscheiden den Zugang sperren und Kundenkonten getrennt halten.

1. Bereiten Sie zuerst vertrauenswürdige Server vor. Prüfen Sie Lizenz und Firmenregeln ([Darf ich Proxy Workbench bei der Arbeit nutzen?](use-at-work.de.md)). Nutzen Sie [einen eigenen Server](own-server.de.md) oder bezahlte Proxys des Teams, niemals fremde kostenlose Server für Arbeitsdaten.
2. Für bis zu zehn Personen mit einer gemeinsamen IPv4-Adresse auf einem eigenen Linux-Server führen Sie den schrittweisen Team-Befehl aus ([Ein Linux-Server ohne Bildschirm](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Dabei bleibt die Freigabe ausgeschaltet, bis Sie `--confirm` angeben; unterstützt werden bis zu drei Geräte pro Person, mit Anzeige von täglichem Datenlimit, Geschwindigkeit und Ablaufdatum. Außerdem können Sie Limits anpassen (`limits`) oder eine `systemd`-Unit ausgeben (`service`), ohne das System zu verändern.
3. Wenn Sie stattdessen von Ihrem Computer teilen möchten, öffnen Sie **Internet → Alle Wege und Einstellungen → Für Fortgeschrittene → Eigenes Internet teilen**, legen Sie die Zahl der Gäste (bis zu 20), das tägliche Datenvolumen pro Person und die Laufzeit (1 bis 365 Tage) fest, prüfen Sie die offenen Ports und senden Sie jeder Person eine eigene Einladung ([Anderen Zugang geben](../vpn/access-for-others.md)). Die von Gästen geöffneten Websites sehen Ihre IP-Adresse. Für eigene Abos pro Gerät (bis zu 32 aktive Freigaben, 60 s bis 90 Tage) nutzen Sie [Gerätefreigaben](../vpn/vpn-grants.md). Für lesenden API-v1-Zugriff auf Pools oder Sammlungen nutzen Sie [Team-Zugang](../gateway/team-access.md).
4. Sperren Sie alle Zugänge einer ausscheidenden Person in einem Schritt. Verknüpfen Sie die Freigabe-IDs und Gast-API-Schlüssel-IDs jedes Teammitglieds einmalig mit `team bind <member> <id>`. Wenn jemand geht, prüfen Sie die Vorschau mit `team leave <member>` und bestätigen Sie mit `team leave <member> --confirm`: Damit werden alle Geräte dieser Person auf dem Server gesperrt, ihre alten privaten Einladungsdateien gelöscht, verknüpfte Gerätefreigaben und Gast-API-Schlüssel widerrufen sowie getrennte `closed`- und `failed`-Listen ausgegeben. Beim Teilen vom Computer klicken Sie in der Zeile dieser Person auf **Ausschalten** (Gäste mit Hysteria 2 müssen sich eventuell neu verbinden).
5. Nutzen Sie bei Bedarf die Anmeldung per Arbeitskonto (OIDC) für die HTTP-API. Kopieren Sie das fertige Beispiel in [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`): Der API-Container bleibt in einem rein internen Docker-Netz ohne freigegebene Ports, und das Deaktivieren eines Arbeitskontos beendet den Zugriff bei der nächsten `OIDC_COOKIE_REFRESH`-Prüfung (standardmäßig nach 15 Minuten). Dieses Beispiel schützt nur den HTTP-/API-Zugriff; für VPN-Tunnel sperren Sie die Person mit `team leave` oder verwalten Sie Geräte über Ihr eigenes Headscale-/Tailscale-Netz ([Einen eigenen Tailscale-Exit-Knoten nutzen](../gateway/tailnet-exit.md)).
6. Erneuern Sie gemeinsame statische Schlüssel. Das Widerrufen eines Abos stoppt künftige Downloads, löscht aber keinen statischen Serverschlüssel, der bereits auf einem alten Gerät gespeichert ist. Ersetzen Sie diesen Schlüssel auf Ihrem Server.
7. Trennen Sie Kundenkonten einer Agentur (mit Erlaubnis des Kunden). Bewahren Sie den eigenen Proxy jedes Kunden unter **Meine Proxys** auf oder erstellen Sie einen lokalen TCP-Port pro Kunde unter **Rotierendes Gateway → Gruppen-Ports** ([Gruppen-Ports](../gateway/group-ports.md)).
8. Verknüpfen Sie jeden Kunden-Port mit einem eigenen Browserprofil. Exportieren Sie die Ports für die Browser-Erweiterung ([Browser-Gruppen](../gateway/browser-groups.md)) oder senden Sie sie mit **In einen Antidetect-Browser** an getrennte Profile ([Antidetect-Browser](../gateway/antidetect.md)).

## Wenn es nicht geklappt hat

Wenn Ihr Anbieter eingehende Freigaben blockiert, nutzen Sie [einen eigenen Server](own-server.de.md). Nach einem Neustart der App sind Gruppen-Ports ausgeschaltet; starten Sie sie bei Bedarf erneut. Wenn sich eine ausgeschiedene Person weiter verbindet, prüfen Sie, ob kein separater statischer Schlüssel auf ihr Gerät kopiert wurde.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
