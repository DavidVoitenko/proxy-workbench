---
layout: guide
lang: de
title: "VPN ohne Registrierung, Werbung oder Ausweis"
description: "Proxy Workbench braucht kein Konto, zeigt keine Werbung und fragt weder nach Ausweis noch nach E-Mail oder Telefonnummer. Schritte zum Verbinden und worauf Sie achten sollten."
entrance: open
order: 4.2
---

# VPN ohne Registrierung, Werbung oder Ausweis

[English](no-account-no-ads.md)

Proxy Workbench und **Workbench VPN** brauchen keine Registrierung, zeigen keine Werbung und fragen weder nach Ausweisdokumenten noch nach E-Mail, Telefonnummer, Bankkarte oder Altersprüfung. Laden Sie die App herunter, öffnen Sie sie und klicken Sie auf **Verbinden**.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## Wie Sie sich ohne Registrierung verbinden

1. Laden Sie Proxy Workbench für Ihren Computer oder **Workbench VPN** für Android von der [Download-Seite](https://proxyworkbench.com/download.de.html) herunter. Prüfen Sie unter Windows und Mac zuerst die SHA-256-Prüfsumme ([Download-Warnungen](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Öffnen Sie die App direkt: Es gibt keinen Anmeldebildschirm, kein E-Mail-Formular und keinen Zahlungsschritt.
3. Klicken Sie auf **Verbinden**. Lesen Sie beim ersten Mal den Hinweis zu kostenlosen Servern und klicken Sie dann auf **Verstanden, verbinden** (oder auf **Nur ohne fremde Server**, um sie zu überspringen).
4. Warten Sie auf **Sie sind verbunden** (oder **Verbunden** auf Android). Wenn Sie fertig sind, klicken Sie auf **Trennen**.

Für iPhone oder iPad siehe [Kostenloses VPN auf dem iPhone ohne Computer](iphone-without-computer.de.md). Wenn Sie das VPN nur im Browser nutzen möchten, ohne ein Programm zu installieren, siehe [Browser-Erweiterung](extension.de.md).

## So funktioniert es hier

- **Kein Konto.** Es gibt keine Benutzerprofile, keine Anmeldungen und keine eigenen Server von uns.
- **Keine Werbung und kein Tracking.** Es gibt keine Banner, keine Werbenetzwerke, keine Nutzungsstatistiken und keine automatischen Absturzberichte. Jede Adresse, mit der sich die App verbindet, steht unter [Datenschutz](../privacy.md).
- **Keine Ausweisdokumente.** Es werden niemals Reisepass, Ausweis, Telefonnummer, E-Mail oder Zahlungsmittel verlangt.
- **Offener Code und geprüfte Dateien.** Der Quellcode ist offen ([AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) am Computer, [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) auf Android) mit SHA-256-Prüfsummen für jede Veröffentlichung.

## Worauf Sie bei jedem kostenlosen VPN achten sollten

- **Warum ist es kostenlos?** Ein Server kostet Geld. Prüfen Sie, ob eine App an Werbung, dem Verkauf von Surfdaten oder bezahlten Tarifen verdient. Proxy Workbench nutzt offene Listen fremder Server, statt eigene bezahlte Server zu betreiben.
- **App-Berechtigungen.** Auf Android fragt **Workbench VPN** nur nach der VPN-Berechtigung, nach der Kamera nur für QR-Codes und nach der Erlaubnis für eigene Updates ([Berechtigungen-Anleitung](android-permissions.de.md)).
- **Sauberer Ausstieg und eigene Kontrolle.** Bevorzugen Sie Open-Source-Werkzeuge, mit denen Sie [das VPN sauber ausschalten oder entfernen](turn-off-vpn.de.md) und jederzeit zu [Ihrem eigenen Server](own-server.de.md) wechseln können, wenn Sie eine vertrauenswürdige Verbindung brauchen.

## Warum ist es ohne Werbung und ohne Konto kostenlos?

Proxy Workbench ist ein Open-Source-Programm, das Sie über öffentliche Listen fremder Server und Proxys oder über Ihren eigenen Schlüssel verbindet. Es gibt kein Abo, kein Werbenetzwerk und keine Benutzerkonten, die betrieben werden müssten.

## Heißt „ohne Registrierung“, dass ich unsichtbar bin?

Nein. Wer einen kostenlosen Server betreibt, sieht weiterhin Ihre IP-Adresse und die Namen der Websites, die Sie öffnen. Geben Sie über Server von Fremden niemals Passwörter ein, öffnen Sie kein Online-Banking und senden Sie keine Dokumente ([Wie sicher ist das?](is-it-safe.de.md)).

## Kann ich es auf dem Handy auch ohne Konto nutzen?

Ja. Ab Android 8 installieren Sie **Workbench VPN** von der Download-Seite und verbinden sich mit einem Tipp, ohne ein Profil zu erstellen ([Android-Anleitung](phone-android.de.md)).

## Wenn es nicht geklappt hat

- **Ihr System warnt vor einem unsignierten Download.** Vergleichen Sie vor dem Öffnen die SHA-256-Prüfsumme auf der Download-Seite ([Details](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **Kein kostenloser Server hat geantwortet.** Klicken Sie auf **Erneut versuchen**, probieren Sie ein anderes Land oder lesen Sie [Es funktioniert nicht](it-does-not-work.de.md).
- **Sie brauchen Online-Banking oder möchten sich bei Konten anmelden.** Kostenlose Server gehören Fremden; nutzen Sie dafür [Ihren eigenen Server](own-server.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
