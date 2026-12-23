---
layout: guide
lang: de
title: "Gesperrte Webseiten auf einem Android-Handy öffnen"
description: "Installieren Sie eine App und drücken Sie eine Taste. Sie brauchen weder Computer noch Konto."
entrance: open
order: 2
---

# Gesperrte Webseiten auf einem Android-Handy öffnen

[English](phone-android.md)

Für das Handy gibt es eine eigene kostenlose App: Workbench VPN. Sie brauchen weder Computer noch Konto. Die App ist für Android 10 oder neuer gedacht.

> **Die App ist neu.** Wir haben die Android-App in einem Emulator mit Android 10 und 14 getestet und auf einem echten Handy verbunden. In einem Netz mit echten Sperren hat sie noch niemand ausprobiert. Deshalb funktioniert sie möglicherweise nicht auf Ihrem Gerät. Sie können sie jederzeit löschen.

**Die Taste, die Sie brauchen: Verbinden**

## So geht es

1. Öffnen Sie auf dem Handy die [Downloadseite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und tippen Sie auf die Android-Datei. Ihr Name endet auf `.apk`. Laden Sie sie nur dort herunter, niemals aus einem Chat.
2. Öffnen Sie die heruntergeladene Datei. Android fragt, ob Ihr Browser Apps installieren darf. Erlauben Sie es und tippen Sie auf **Installieren**.
3. Öffnen Sie **Workbench VPN** und tippen Sie auf **Los geht’s**, dann auf **Verbinden**.
4. Die App fragt nach kostenlosen Servern. Tippen Sie auf **Verstanden, verbinden** oder **Ohne fremde Server**.
5. Android warnt, dass die App Ihren Datenverkehr überwachen kann. Diese Warnung erscheint bei jedem VPN. Stimmen Sie zu.
6. Sobald **Verbunden** angezeigt wird, öffnen Sie die Webseite, die vorher nicht erreichbar war.
7. Entziehen Sie die Berechtigung aus Schritt 2 wieder: Suchen Sie in den Einstellungen des Handys nach „Unbekannte Apps“, wählen Sie Ihren Browser aus und schalten Sie die Berechtigung aus.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN auf einem Handy: Verbunden, Land und Geschwindigkeit" width="260">

**Gut zu wissen.** Kostenlose Server gehören anderen Menschen. Ihre Betreiber können sehen, welche Webseiten Sie öffnen. Für Webseiten und Videos sind sie in Ordnung. Passwörter und Bankgeschäfte sollten Sie darüber nicht aufrufen. Wenn die App einen Weg ohne Server nutzt, sieht Ihr Internetanbieter weiterhin, welche Webseiten Sie öffnen.

## Was die App noch kann

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Die Seite Länder: Schnellstes und die Liste; Balken zeigen, wie schnell jedes Land antwortet" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Die Seite Mein eigener Proxy mit der Taste Prüfen und verbinden" width="260"></p>

- **Ein anderes Land.** Tippen Sie unten auf **Länder** und wählen Sie eines aus. Anfangs ist **Schnellstes Land** ausgewählt.
- **Die Bank vom VPN ausnehmen.** Tippen Sie auf **Mehr**, dann auf **Apps über VPN** und schalten Sie die Bank in der Liste aus.
- **Ihr eigener Proxy.** Tippen Sie auf **Mehr**, dann auf **Mein eigener Proxy**. Fügen Sie die Zeile des Anbieters ein und tippen Sie auf **Prüfen und verbinden**. [Mehr dazu](own-proxy.de.md).
- **ChatGPT und andere KI-Dienste.** Tippen Sie auf **Mehr**, dann auf **KI-Dienste**. Wählen Sie die gewünschten Dienste aus. Die App sucht einen Server, über den Sie sie erreichen können. [Mehr dazu](ai-services.de.md)
- **Automatisch einschalten.** Tippen Sie auf **Mehr**, dann auf **Automatisch einschalten**. Die Seite zeigt zwei Schritte in den Android-Einstellungen.
- **Die App an jemanden in Ihrer Nähe weitergeben.** Tippen Sie auf **Mehr**, dann auf **App teilen**. Das andere Handy braucht dafür Internet. Ohne Internet wählen Sie **Über WLAN teilen** oder **Als Datei senden**.
- **Immer Ihre Adresse verbergen.** Tippen Sie auf **Mehr**, dann auf **Seiten über VPN**, und schalten Sie **Meine Adresse immer verbergen** ein. Webseiten öffnen sich dann nur über einen Server. Schließt Android die App selbst, sehen Webseiten Ihre Adresse wieder. Dagegen hilft **Verbindungen ohne VPN blockieren** in den VPN-Einstellungen von Android.
- **Neue Versionen bekommen.** Die App aktualisiert sich selbst. Manchmal bittet Android Sie um Bestätigung. Alles dazu finden Sie unter **Mehr** → **Aktualisierung**.

Die App stellt eine Verbindung her, zeigt aber keine Proxy-Liste. Proxys finden und kopieren können Sie [am Computer](find-free-proxies.de.md).

## Wenn es nicht funktioniert

- **Das Handy warnt vor der Datei.** „Unbekannter Entwickler“ ist bei Apps außerhalb des App Stores normal. Nennt das Handy einen Virus oder eine schädliche App, brechen Sie ab und schalten Sie den Schutz nicht aus.
- **Die Datei lässt sich nicht installieren.** Suchen Sie in den Einstellungen unter **Über das Telefon** nach der Android-Version. Sie brauchen Android 10 oder neuer.
- **„Verbindung noch nicht möglich“.** Tippen Sie auf **Erneut versuchen**. Gibt es die Taste **Anderes Netz wählen**, versuchen Sie es damit.
- **Eine Webseite lässt sich nicht öffnen.** Tippen Sie auf **Mehr**, dann auf **Hilfe** und **Eine Seite öffnet sich nicht?** Geben Sie die Adresse ein.
- **Ein anderes VPN ist eingeschaltet.** Android erlaubt nur eines. Schalten Sie das andere aus.
- **Nur wenige Webseiten funktionieren, zum Beispiel Banken.** Lesen Sie [Nur erlaubte Webseiten öffnen](allowed-sites-only.de.md).
- **Die App verhält sich merkwürdig.** [Berichten Sie uns davon](it-does-not-work.de.md#fragen-sie-andere). So können wir die App auch für andere verbessern.

## Für Fortgeschrittene

- **Eigener Server.** In das Feld unter **Mehr → Mein eigener Proxy** können Sie auch Serverlinks wie `vless://…` einfügen. [Ihr eigener Server](i-have-a-key.de.md).
- **Server vom Computer übernehmen.** Drücken Sie am Computer **Telefon verbinden**, wählen Sie **Android** und richten Sie die Kamera auf den Code. Damit wird die App übertragen. Drücken Sie **Die App ist installiert**. Scannen Sie den nächsten Code mit Ihren Servern in der App unter **Mehr → Mein eigener Proxy → QR-Code scannen**.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
