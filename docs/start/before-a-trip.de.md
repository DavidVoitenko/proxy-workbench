---
layout: guide
lang: de
title: "Vor der Reise vorbereiten"
description: "Speichern Sie die App, eine Serverreserve und Offline-Dateien, solange Ihr normales Internet noch funktioniert."
entrance: open
order: 35
---

# Vor der Reise vorbereiten

[English](before-a-trip.md)

Sie reisen an einen Ort, an dem die Download-Seite oder die üblichen Server gesperrt sein können. Deshalb sollten Sie die App und funktionierende Server vorher bereithalten.

1. Aktualisieren Sie Proxy Workbench auf Ihrem Computer und Android-Handy, solange Sie noch normales Internet haben. Speichern Sie die Installationsdatei von der [Download-Seite](https://proxyworkbench.com/download.de.html) auf einem USB-Stick oder Handy und [prüfen Sie die Prüfsumme](../program/download-warnings.md).
2. Öffnen Sie **Internet → Land** (auf Android: **Länder**), prüfen Sie ein paar Länder, die Sie brauchen könnten, und tippen Sie bei funktionierenden Servern auf den Stern, damit die App sie zuerst probiert ([Ein Land auswählen](choose-country.de.md)).
3. Legen Sie eine Reserve im normalen WLAN an: Öffnen Sie **Alle Wege und Einstellungen → Herausfinden, warum sich eine Seite nicht öffnet** und klicken Sie auf **Vorbereiten** (auf Android: tippen Sie im Bereich **Gesperrte Netze** auf **Vorbereiten**). Die App speichert funktionierende Server im Voraus ([Es öffnen sich nur erlaubte Websites](allowed-sites-only.de.md)).
4. Wenn Sie einen eigenen Server haben, fügen Sie ihn unter **Ich habe einen eigenen Proxy** hinzu und prüfen Sie, ob die Verbindung klappt ([Eigenen Server verbinden](i-have-a-key.de.md)). Kostenlose Server kommen und gehen und sind für Passwörter oder Online-Banking nicht sicher.
5. Erstellen Sie eine Offline-Sicherungsdatei `.pwopen` unter **Alle Wege und Einstellungen → App teilen → GitHub nicht erreichbar? → Ohne Internet weitergeben → Datei erstellen**, und schreiben Sie das Passwort getrennt auf Papier ([Die App ohne Internet weitergeben](without-internet.de.md)).
6. Wenn Sie in Cafés und im Hotel-WLAN automatischen Schutz möchten, öffnen Sie **Alle Wege und Einstellungen → Fremde Netze** und schalten Sie **VPN in Netzen einschalten, die ich nicht als meine markiert habe** ein. Prüfen Sie vor der Reise die örtlichen Regeln ([Ist ein VPN bei Ihnen legal?](is-vpn-legal.de.md)).

Proxy Workbench erstellt noch kein Reisepaket für ein gewähltes Land mit einem Klick. Diese Schritte stellen dieselben Teile manuell zusammen.

## Wenn es nicht geklappt hat

- **Die Reserve ist leer oder veraltet.** Klicken Sie vor der Abreise im normalen WLAN erneut auf **Vorbereiten** und erlauben Sie einmal kostenlose Server, wenn Sie sie nutzen möchten.
- **Die Download-Seite öffnet sich nach der Ankunft nicht.** Installieren Sie die App von Ihrem USB-Stick oder aus der `.pwopen`-Datei, oder geben Sie sie von einem zweiten Gerät über WLAN weiter ([Die App ohne Internet weitergeben](without-internet.de.md)).
- **Am Zielort ist die VPN-Nutzung eingeschränkt.** Prüfen Sie zuerst die örtlichen Gesetze und lassen Sie die App ausgeschaltet, wo es nötig ist ([Ist ein VPN bei Ihnen legal?](is-vpn-legal.de.md)).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
