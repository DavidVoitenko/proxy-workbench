---
layout: guide
lang: de
title: "Hinweis für Lehrkräfte und Bibliothekspersonal"
description: "Richten Sie Proxy Workbench auf einem gemeinsamen Computer ohne Admin-Rechte ein und erklären Sie die sichere Nutzung."
entrance: open
order: 4.9
---

# Hinweis für Lehrkräfte und Bibliothekspersonal

[English](teachers-and-libraries.md)

Sie betreuen gemeinsame Computer in einer Schule oder Bibliothek und möchten die App sauber ohne Admin-Rechte einrichten sowie die sichere Nutzung erklären.

1. Prüfen Sie zuerst die örtlichen Regeln. Lesen Sie die Richtlinien Ihrer Schule oder Bibliothek ([Darf ich Proxy Workbench bei der Arbeit nutzen?](use-at-work.de.md), [VPN ohne Registrierung, Werbung oder Ausweis](no-account-no-ads.de.md)), aber fragen Sie auf verwalteten Geräten vorher die IT-Administration, bevor Sie Netzwerkeinstellungen ändern.
2. Nutzen Sie eine portable Kopie ohne Admin-Rechte. Entpacken Sie das portable Windows-ZIP in einen beschreibbaren Benutzerordner oder starten Sie das Linux-AppImage; beides installiert keinen Systemdienst ([Portabler Modus](../program/portable.md)). Prüfen Sie vorher die SHA-256-Prüfsumme ([Download-Warnungen](../program/download-warnings.md)).
3. Geben Sie jedem Gast eine eigene Gastsitzung. Speichern Sie auf einem gemeinsamen Gerät niemals Passwörter oder persönliche Serverlinks. Klicken Sie nach der Nutzung auf **Trennen**, beenden Sie die App und schließen Sie die Gastsitzung. Der [Bereinigungsbefehl](../privacy.md) behält Einstellungen, persönliche Einträge, Backups und Browserdaten.
4. Teilen Sie drei einfache Regeln. Kostenlose Server gehören Fremden: Nutzen Sie sie nur zum offenen Lesen und nie für Passwörter, E-Mails oder Banking ([Wie sicher ist das?](is-it-safe.de.md)). Schließen Sie jede Seite mit einem [Zertifikatsfehler](certificate-error.de.md). Klicken Sie am Ende auf **Trennen** ([Beliebiges VPN ausschalten oder entfernen](turn-off-vpn.de.md)).
5. Helfen Sie Gästen beim sicheren Start auf eigenen Geräten. Zeigen Sie die eingebaute Browser-Demo ohne Netzwerkanfragen oder geben Sie geprüfte Dateien offline weiter ([Die App ohne Internet weitergeben](without-internet.de.md)).

## Wenn es nicht geklappt hat

Prüfen Sie die Schreibrechte des Ordners und die Quarantäne Ihres Virenschutzes, falls eine Datei verschwindet ([Download-Warnungen](../program/download-warnings.md)). Wenn das Netz nur wenige Websites durchlässt, lesen Sie [Es öffnen sich nur erlaubte Websites](allowed-sites-only.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
