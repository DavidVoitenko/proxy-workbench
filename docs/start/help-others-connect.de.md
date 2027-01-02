---
layout: guide
lang: de
title: "Anderen den Zugang ins Internet ermöglichen"
description: "Betreiben Sie einen Snowflake-Helfer für Tor aus Proxy Workbench heraus, mit Tageslimit und Zeitfenster."
entrance: expert
order: 33.5
---

# Anderen den Zugang ins Internet ermöglichen

[English](help-others-connect.md)

Ihr Internet ist offen und Sie möchten Menschen in eingeschränkten Netzen helfen, Tor zu erreichen, ohne dass Websites Ihre IP-Adresse sehen.

1. Installieren Sie `snowflake-proxy` vom Tor Project. Folgen Sie der [Anleitung zur eigenständigen Snowflake-Einrichtung](https://community.torproject.org/relay/setup/snowflake/). Wenn Sie kein separates Programm installieren möchten, können Sie stattdessen die Browsererweiterung von [Snowflake](https://snowflake.torproject.org/) nutzen. Die folgenden Schritte gelten für das eigenständige Programm.
2. Öffnen Sie den Helfer-Bereich in Proxy Workbench. Gehen Sie zu **Internet → Alle Wege und Einstellungen → Mit anderen → Fremden Menschen helfen**.
3. Wählen Sie die Programmdatei aus. Wenn Proxy Workbench `snowflake-proxy` nicht automatisch gefunden hat, klicken Sie auf **Auswählen…** und wählen Sie die Datei. Wenn Sie das Programm noch nicht haben, zeigt der Bereich **Snowflake-Website öffnen** an.
4. Legen Sie Grenzen fest. Tragen Sie **Personen gleichzeitig** (1 bis 100), optional **Datenvolumen pro Tag, MB** sowie optionale lokale Zeiten (**Ab wann** und **Bis wann**) ein. Lassen Sie die Kästchen für Akku und nach Datenmenge abgerechnetes Internet leer, damit die Hilfe automatisch pausiert.
5. Prüfen Sie die Warnhinweise und schalten Sie die Hilfe ein. Klicken Sie auf **Anzeigen, was sich ändert**, lesen Sie die Hinweise (die Menschen, denen Sie helfen, und das Tor Project sehen Ihre IP-Adresse; Websites sehen einen Tor-Exit-Server; Uploads können langsamer werden), aktivieren Sie **Ich habe das gelesen und möchte helfen** und klicken Sie auf **Helfen beginnen**.
6. Halten Sie die Hilfe jederzeit an oder ändern Sie die Grenzen. Klicken Sie auf **Nicht mehr helfen**, um zu pausieren und Einstellungen zu ändern. Wenn Sie stattdessen einer befreundeten Person direkt helfen oder die App offline weitergeben möchten, sehen Sie unter [Teilen Sie Ihr Internet mit jemandem aus Ihrem Umfeld](help-relatives.de.md) und [Die App ohne Internet weitergeben](without-internet.de.md) nach.

## Wenn es nicht geklappt hat

Prüfen Sie, ob Sie die eigentliche Programmdatei `snowflake-proxy` ausgewählt haben. Füllen Sie beide Zeitfelder aus oder lassen Sie beide leer, um rund um die Uhr zu helfen. Strenges NAT oder Firewalls können Verbindungen blockieren. Weitere Möglichkeiten finden Sie unter [Anderen Zugang geben](../vpn/access-for-others.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
