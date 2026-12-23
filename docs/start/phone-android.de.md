---
layout: guide
lang: de
title: "Gesperrte Websites auf einem Android-Handy öffnen"
description: "Installieren Sie eine App und drücken Sie einen Knopf. Sie brauchen weder Computer noch Konto."
entrance: open
order: 2
---

# Gesperrte Websites auf einem Android-Handy öffnen

[English](phone-android.md)

Für das Handy gibt es eine eigene kostenlose App: Workbench VPN. Sie brauchen weder Computer noch Konto. Die App ist für Android 10 oder neuer gedacht.

**Der Knopf, den Sie brauchen: Verbinden**

## So geht es

1. Öffnen Sie auf dem Handy die [Downloadseite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und tippen Sie auf die Android-Datei `.apk`. Laden Sie sie nur dort herunter, niemals aus einem Chat.
2. Öffnen Sie die Datei. Android fragt, ob Ihr Browser Apps installieren darf. Erlauben Sie es und tippen Sie auf **Installieren**.
3. Öffnen Sie **Workbench VPN** und tippen Sie auf **Los geht’s**, dann auf **Verbinden** und **Verstanden, verbinden**. Wenn Sie keine fremden Server nutzen möchten, tippen Sie auf **Ohne Server anderer**.
4. Android warnt, dass die App Ihren Datenverkehr überwachen kann. Diese Warnung erscheint bei jeder VPN-App, weil der gesamte Datenverkehr durch sie läuft. Der Betreiber eines kostenlosen Servers kann sehen, welche Websites Sie öffnen. Wenn das für Sie in Ordnung ist, stimmen Sie zu.
5. Sobald **Verbunden** angezeigt wird, öffnen Sie die Website, die vorher nicht erreichbar war.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN auf einem Handy: Verbunden, Land und Geschwindigkeit" width="260">

**Gut zu wissen.** Kostenlose Server gehören anderen Menschen. Ihre Betreiber können sehen, welche Websites Sie öffnen. Für Websites und Videos sind sie in Ordnung. Passwörter und Bankgeschäfte sollten Sie darüber nicht aufrufen. Wenn die App einen Weg ohne Server nutzt, sieht Ihr Internetanbieter weiterhin, welche Websites Sie öffnen.

## Was die App noch kann

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Die Seite Länder: Schnellster Server und die Liste; Balken zeigen, wie schnell jedes Land antwortet" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Die Seite Eigener Server oder Proxy mit dem Knopf Prüfen und verbinden" width="260"></p>

- **Ein anderes Land.** Tippen Sie unten auf **Länder** und wählen Sie eines aus. Anfangs ist **Schnellster Server** ausgewählt. [Mehr dazu](choose-country.de.md)
- **Die Bank vom VPN ausnehmen.** Tippen Sie auf **Mehr**, dann auf **Apps über VPN** und schalten Sie die Bank in der Liste aus.
- **Ist dieser Server gut?** Tippen Sie auf **Geschwindigkeit und Adresse**, dann auf **Prüfen**. [Was die Begriffe bedeuten](check-connection.de.md)
- **Ihr eigener Proxy.** Tippen Sie auf **Mehr**, dann auf **Eigener Server oder Proxy**. Fügen Sie die Zeile des Anbieters ein und tippen Sie auf **Prüfen und verbinden**. [Mehr dazu](own-proxy.de.md).
- **ChatGPT und andere KI-Dienste.** Tippen Sie auf **Mehr**, dann auf **Für KI-Dienste**. Wählen Sie die gewünschten Dienste aus. Die App sucht einen Server, über den Sie sie erreichen können. [Mehr dazu](ai-services.de.md)
- **Automatisch einschalten.** Tippen Sie auf **Mehr**, dann auf **Automatisch einschalten**. Die Seite zeigt zwei Schritte in den Android-Einstellungen.
- **Die App an jemanden in Ihrer Nähe weitergeben.** Tippen Sie auf **Mehr**, dann auf **App teilen**. Das andere Handy braucht dafür Internet. Ohne Internet wählen Sie **Über WLAN teilen** oder **Als Datei senden**.
- **Immer Ihre Adresse verbergen.** Tippen Sie auf **Mehr**, dann auf **Seiten über VPN**, und schalten Sie **Meine Adresse immer verbergen** ein. Websites öffnen sich dann nur über einen Server. Schließt Android die App selbst, sehen Websites Ihre Adresse wieder. Dagegen hilft **Verbindungen ohne VPN blockieren** in den VPN-Einstellungen von Android.
- **Neue Versionen bekommen.** Die App aktualisiert sich selbst. Manchmal bittet Android Sie um Bestätigung. Alles dazu finden Sie unter **Mehr** → **Aktualisierung**.
- **Kostenlose Proxys für eine andere App.** Tippen Sie auf **Mehr**, dann auf **Kostenlose Proxys**. [Mehr dazu](find-free-proxies.de.md#auf-einem-android-handy)
- **Ihre Sprache.** Die App spricht 18 Sprachen und richtet sich nach der Sprache des Handys. Unter **Mehr** → **Sprache** ändern Sie nur die App.

**Nach der Installation.** Entziehen Sie die Berechtigung aus Schritt 2 wieder: Suchen Sie in den Einstellungen des Handys nach „Unbekannte Apps“, wählen Sie Ihren Browser aus und schalten Sie sie aus.

**Was die App darf.** Kamera: nur zum Scannen eines Codes, Android fragt vorher. Apps installieren: nur eigene Aktualisierungen. Die App fragt nicht nach Kontakten, Standort, Dateien oder Nachrichten.

## Wenn es nicht funktioniert

- **Das Handy warnt vor der Datei.** „Unbekannter Entwickler“ ist bei Apps außerhalb des App Stores normal. Nennt das Handy einen Virus oder eine schädliche App, brechen Sie ab und schalten Sie den Schutz nicht aus.
- **Die Datei lässt sich nicht installieren.** Suchen Sie in den Einstellungen unter **Über das Telefon** nach der Android-Version. Sie brauchen Android 10 oder neuer.
- **„Verbindung noch nicht möglich“.** Tippen Sie auf **Erneut versuchen**. Gibt es den Knopf **Anderes Netz wählen**, versuchen Sie es damit.
- **Eine Website lässt sich nicht öffnen.** Tippen Sie auf **Mehr** und dann auf **Eine Seite öffnet sich nicht?** Geben Sie die Adresse ein.
- **Ein anderes VPN ist eingeschaltet.** Android erlaubt nur eines. Schalten Sie das andere aus.
- **Nur wenige Websites funktionieren, zum Beispiel Banken.** Lesen Sie [Nur erlaubte Websites öffnen](allowed-sites-only.de.md).


## Für Fortgeschrittene

- **Ihr eigener Server.** In das Feld unter **Mehr** → **Eigener Server oder Proxy** können Sie auch Serverlinks wie `vless://…` einfügen. [Ihr eigener Server](i-have-a-key.de.md).
- **Server vom Computer übernehmen.** Drücken Sie am Computer **Alle Wege und Einstellungen** und dann **Telefon, Fernseher, Konsole oder Router verbinden**, wählen Sie **Android** und richten Sie die Kamera auf den Code. Damit wird die App übertragen. Drücken Sie **Die App ist installiert**. Scannen Sie den nächsten Code mit Ihren Servern in der App unter **Mehr** → **Eigener Server oder Proxy** → **QR-Code scannen**.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
