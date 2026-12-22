---
layout: guide
lang: de
title: "Gesperrte Webseiten auf einem Android-Handy öffnen"
description: "Installieren Sie eine App und tippen Sie auf einen Knopf. Für den Anfang brauchen Sie keinen Computer, keinen Schlüssel und kein Konto."
entrance: open
order: 5
---

# Gesperrte Webseiten auf einem Android-Handy öffnen

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen Workbench VPN in einer neueren Version als 3.3.3.** Die Version 3.3.3 funktioniert nur mit Ihrem eigenen Trojan/TLS-Server und hat diesen Knopf nicht. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, warten Sie auf die nächste.
<!-- {% endcomment %} -->

Für das Handy gibt es eine eigene App, Workbench VPN. Für den Anfang brauchen Sie keinen Computer, keinen Schlüssel und kein Konto. Die App ist für Handys mit Android 10 oder neuer gemacht.

> **Die App ist neu.** Auf echten Handys hat sie noch niemand geprüft. Es kann also sein, dass sie auf Ihrem nicht funktioniert. Sie können sie jederzeit löschen.

**Diesen Knopf brauchen Sie: Einschalten (Turn on)**

## So geht es

1. Öffnen Sie am Handy die [Download-Seite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und tippen Sie auf die Android-Datei. Ihr Name endet auf `.apk`. Nehmen Sie die Datei nur von dort, nie aus einem Chat.
2. Öffnen Sie die heruntergeladene Datei. Android fragt, ob Ihr Browser Apps installieren darf. Erlauben Sie es und tippen Sie auf **Installieren**.
3. Nehmen Sie diese Erlaubnis wieder zurück: Suchen Sie in den Einstellungen des Handys nach „unbekannte Apps“, wählen Sie Ihren Browser und schalten Sie die Erlaubnis aus. Dann kann Ihnen keine Website auf diesem Weg eine App anbieten.
4. Öffnen Sie **Workbench VPN**, suchen Sie den Bereich **Offenes Internet** (Open internet) und tippen Sie auf **Einschalten** (Turn on).
5. Android warnt, dass die App Ihren Datenverkehr überwachen kann. Das schreibt Android bei jedem VPN. Stimmen Sie zu. In der App steht dann **Umgehung ist eingeschaltet · kein Server** (Bypass is on · no server).
6. Öffnen Sie die Website, die sich vorher nicht öffnen ließ.

<!-- screenshot: ../assets/screenshots/open/android-on.png | alt: Workbench VPN meldet auf einem Handy: Umgehung ist eingeschaltet, kein Server -->

Dieser Weg verbirgt den Namen der Website vor dem Filter. Ihre IP-Adresse, also die Nummer Ihres Anschlusses, bleibt gleich. Für manche Webseiten brauchen Sie deshalb zusätzlich einen Schlüssel.

## Schlüssel hinzufügen, wenn sich eine Website immer noch nicht öffnet

1. Kopieren Sie [den Schlüssel](i-have-a-key.de.md) auf dem Handy.
2. Tippen Sie auf **Links oder ein Abo hinzufügen** (Add links or a subscription), dann auf **Aus der Zwischenablage einfügen** (Paste from the clipboard) und **Weiter** (Next). Die App zeigt, was sie gefunden hat. Einen Schlüssel nennt sie „Knoten“ (node).
3. Tippen Sie auf **Knoten hinzufügen** (Add the nodes) und dann auf **Einschalten** (Turn on). In der App steht dann **Verbunden** (Connected).

## Wenn es nicht geklappt hat

- **Das Handy warnt vor der Datei.** „Unbekannter Entwickler“ ist bei einer App üblich, die nicht aus dem Store kommt. Nennt das Handy aber einen Virus oder bezeichnet es die App als schädlich, hören Sie auf und schalten Sie den Schutz nicht aus.
- **Die Datei lässt sich nicht installieren.** Schauen Sie in den Einstellungen unter **Über das Telefon** nach, ob dort Android 10 oder neuer steht. Die Version passt? Schreiben Sie die Meldung ab und [fragen Sie uns](it-does-not-work.de.md).
- **Sie möchten sehen, was gesperrt ist.** Schalten Sie die App aus und tippen Sie auf **Umgehung testen** (Test the bypass). Die App probiert YouTube, Discord und Instagram aus.
- **Ein anderes VPN ist eingeschaltet.** Android erlaubt nur eines. Schalten Sie das andere aus.
- **Eine Bank-App will nicht funktionieren.** Tippen Sie für diese Zeit in Workbench VPN auf **Ausschalten** (Turn off).
- **Nur Banken und Behörden öffnen sich.** Lesen Sie [Nur wenige erlaubte Webseiten lassen sich öffnen](allowed-sites-only.de.md).
- **Die App verhält sich seltsam.** [Sagen Sie uns bitte, was passiert ist](it-does-not-work.de.md). Das hilft, den Fehler auch für andere zu beheben.
