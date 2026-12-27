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
2. Laden Sie bis zu zehn Personen mit Limits und Ablaufdatum ein. Legen Sie unter **Internet → Alle Wege und Einstellungen → Für Fortgeschrittene → Eigenes Internet teilen** die Zahl der Gäste (bis zu 20), das tägliche Datenvolumen pro Person und die Laufzeit (1 bis 365 Tage) fest, prüfen Sie die offenen Ports und senden Sie jeder Person eine eigene Einladung ([Anderen Zugang geben](../vpn/access-for-others.md)). Die von Gästen geöffneten Websites sehen Ihre IP-Adresse. Für eigene Abos pro Gerät (bis zu 32 aktive Freigaben, 60 s bis 90 Tage) nutzen Sie [Gerätefreigaben](../vpn/vpn-grants.md). Für lesenden API-v1-Zugriff auf Pools oder Sammlungen nutzen Sie [Team-Zugang](../gateway/team-access.md).
3. Sperren Sie den Zugang, wenn jemand geht. Klicken Sie unter **Eigenes Internet teilen** in der Zeile dieser Person auf **Ausschalten**, damit alle anderen weiterarbeiten können (Gäste mit Hysteria 2 müssen sich eventuell neu verbinden). Für Geräte-Abos öffnen Sie **Quellen → Gerätezugriff verwalten** und wählen **Zugriff widerrufen** (oder `vpn-grants revoke`). Für API-Schlüssel führen Sie `team-access revoke --key-id <ID>` aus.
4. Erneuern Sie gemeinsame statische Schlüssel. Das Widerrufen eines Abos stoppt künftige Downloads, löscht aber keinen statischen Serverschlüssel, der bereits auf einem alten Gerät gespeichert ist. Ersetzen Sie diesen Schlüssel auf Ihrem Server.
5. Trennen Sie Kundenkonten einer Agentur (mit Erlaubnis des Kunden). Bewahren Sie den eigenen Proxy jedes Kunden unter **Meine Proxys** auf oder erstellen Sie einen lokalen TCP-Port pro Kunde unter **Rotierendes Gateway → Gruppen-Ports** ([Gruppen-Ports](../gateway/group-ports.md)).
6. Verknüpfen Sie jeden Kunden-Port mit einem eigenen Browserprofil. Exportieren Sie die Ports für die Browser-Erweiterung ([Browser-Gruppen](../gateway/browser-groups.md)) oder senden Sie sie mit **In einen Antidetect-Browser** an getrennte Profile ([Antidetect-Browser](../gateway/antidetect.md)).

## Wenn es nicht geklappt hat

Wenn Ihr Anbieter eingehende Freigaben blockiert, nutzen Sie [einen eigenen Server](own-server.de.md). Nach einem Neustart der App sind Gruppen-Ports ausgeschaltet; starten Sie sie bei Bedarf erneut. Wenn sich eine frühere Person weiter verbindet, prüfen Sie, ob kein separater statischer Schlüssel auf ihr Gerät kopiert wurde.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
