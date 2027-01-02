---
layout: guide
lang: de
title: "Kostenloses VPN für Android ohne Registrierung"
description: "Installieren Sie Workbench VPN auf Android 8 oder neuer als APK: ohne Konto, ohne Werbung und mit minimalen Berechtigungen."
entrance: open
order: 63
---

# Kostenloses VPN für Android ohne Registrierung

[English](free-vpn-android.md)

**Workbench VPN** ist eine kostenlose Open-Source-App (GPL-3.0) für Smartphones und Tablets ab Android 8. Sie braucht kein Konto, zeigt keine Werbung, benötigt keinen Computer und verbindet Sie mit einem Tipp.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So installieren und verbinden Sie sich auf Android

1. Öffnen Sie auf dem Handy die [Download-Seite](https://proxyworkbench.com/download.de.html#android) und laden Sie die `.apk`-Datei herunter. `ARM64` passt zu fast jedem modernen Handy; ältere Geräte und manche TV-Boxen brauchen `ARMv7`.
2. Öffnen Sie die Datei. Erlauben Sie Ihrem Browser das Installieren von Apps, wenn Android fragt, und tippen Sie dann auf **Installieren**.
3. Starten Sie **Workbench VPN**, tippen Sie auf **Los geht’s** und dann auf **Verbinden**. Lesen Sie den Hinweis zu kostenlosen Servern und wählen Sie **Verstanden, verbinden** oder **Ohne Server anderer**.
4. Bestätigen Sie die VPN-Abfrage von Android. Sobald **Verbunden** erscheint, öffnen Sie die gewünschte Website oder App.
5. Öffnen Sie danach die Android-Einstellungen, suchen Sie nach „Unbekannte Apps“ und schalten Sie die Installationsberechtigung für Ihren Browser wieder aus.

Vollständige Anleitung mit **Länder**, **Wofür** (Videos, Anrufe, Spiele, KI), **Abgeschirmt** und **Double** sowie **VPN teilen**: [Android-Handy-Anleitung](phone-android.de.md). Kostenlose Server gehören Fremden: Vermeiden Sie darüber Bankgeschäfte und Passwörter ([Wie sicher ist das?](is-it-safe.de.md)).

## Warum gibt es die App als APK und nicht bei Google Play?

Die App erscheint bei GitHub Releases als signierte APK mit SHA-256-Prüfsummen, ohne Store-Konto und ohne Werbung. Laden Sie sie immer nur von der Download-Seite des Projekts herunter, niemals aus Chats. Falls Android eine Entwicklerprüfung für nicht geprüfte Apps verlangt, können Sie sie auch [per USB-Kabel installieren](phone-android.de.md#by-cable).

## Welche Android-Version und welche Berechtigungen braucht sie?

Sie benötigt Android 8 oder neuer. Sie fragt nur nach der VPN-Berechtigung, nach der Kamera nur beim Scannen eines QR-Codes und nach der Erlaubnis, eigene Updates zu installieren. Sie fragt niemals nach Kontakten, Standort, Dateien oder Nachrichten ([Berechtigungen erklärt](android-permissions.de.md)).

## Wie lasse ich meine Banking-App außerhalb des VPNs?

Öffnen Sie **Mehr → Apps über VPN** und schalten Sie Ihre Banking-App in der Liste aus. Sie können Apps auch nach Namen suchen und Android Auto, SMS/RCS oder WLAN-Anrufe außerhalb des VPNs lassen.

## Wenn es nicht geklappt hat

- **Samsung blockiert die Installation.** Schalten Sie die **Automatische Blockierung** unter **Einstellungen → Sicherheit und Datenschutz** während der Installation aus und danach wieder ein.
- **„Beim Parsen des Pakets ist ein Problem aufgetreten.“** Prüfen Sie **Einstellungen → Telefoninfo**: Android 8 oder neuer ist erforderlich. Ältere Handys können ein von einem Computer geteiltes VPN nutzen ([Details](tv-console-router.de.md)).
- **„App ist nicht kompatibel.“** Probieren Sie die `ARMv7`-APK von der Download-Seite (oder `x86-64` für ein Chromebook oder einen Emulator).
- **Ein anderes VPN läuft bereits.** Android erlaubt immer nur ein VPN gleichzeitig. Trennen Sie zuerst die andere App.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
