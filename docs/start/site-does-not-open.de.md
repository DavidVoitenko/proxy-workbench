---
layout: guide
lang: de
title: "Eine Website oder ein Messenger öffnet sich nicht"
description: "Geben Sie die Adresse ein, erfahren Sie, woran es liegt, und bekommen Sie einen Knopf, der helfen kann."
entrance: open
order: 1
---

# Eine Website oder ein Messenger öffnet sich nicht

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Geben Sie die Adresse ein. Die App findet heraus, woran es liegt, und bietet Ihnen einen Knopf an, der helfen kann. Diese Seite ist für den Computer. Am Handy beginnen Sie mit [Android](phone-android.de.md) oder [iPhone](phone-iphone.de.md).

**Diesen Knopf brauchen Sie: Herausfinden**

## So geht es

1. Öffnen Sie Proxy Workbench. Die App erscheint als Seite in Ihrem Browser. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download) (auf Englisch).
2. Wählen Sie links **Offenes Internet**. Beim ersten Mal fragt die App, was Sie tun möchten: Klicken Sie auf **Gesperrte Webseiten öffnen**.
3. Klicken Sie auf **Warum öffnet sich diese Website nicht?** Ein Feld für die Adresse erscheint.
4. Geben Sie bei **Webadresse** die Website ein, zum Beispiel `example.org`. Bei einem Messenger geben Sie dessen Website ein: `whatsapp.com`, `signal.org` oder `discord.com`. Für Telegram gibt es [einen eigenen Knopf](telegram.de.md).
5. Klicken Sie auf **Herausfinden**. Nach kurzer Zeit sehen Sie den Grund in einfachen Worten und darunter einen grünen Knopf.
6. Klicken Sie auf diesen grünen Knopf und folgen Sie dem Hinweis daneben.
7. Laden Sie die Website im Browser neu.

<!-- screenshot: ../assets/screenshots/open/why-result.png | alt: Der Grund, warum sich eine Website nicht öffnet, und ein grüner Knopf, der helfen kann -->

## Welchen Knopf Sie vielleicht sehen

- **Website ohne Server öffnen.** Die App sucht einen kostenlosen Weg um die Sperre herum. Wenn sie meldet, dass der Weg eingeschaltet ist, klicken Sie auf **Für Browser und die meisten Programme nutzen**.
- **Schlüssel hinzufügen.** Diese Website öffnet sich nur über einen Server in einem anderen Land. [Ich habe einen Schlüssel](i-have-a-key.de.md) · [Ich habe keinen Schlüssel](no-key.de.md)
- **Über die Verbindung öffnen.** Sie haben schon einen Schlüssel, und die App wird ihn benutzen.
- **IP-Adresse wechseln.** Mit dem Netz ist alles in Ordnung. Die Website selbst weist Sie ab.

## Wenn es nicht geklappt hat

- **„Die Website lässt sich von hier öffnen.“** Ihr Netz sperrt sie nicht. Laden Sie die Seite neu oder schalten Sie die Erweiterungen Ihres Browsers aus.
- **Die Website öffnet sich, der Messenger aber nicht.** Ein Messenger benutzt auch andere Adressen. [Verbinden Sie sich mit einem Schlüssel](i-have-a-key.de.md).
- **„Das ist eine Vermutung.“** Einige Prüfungen haben keine Antwort bekommen. Warten Sie eine Minute und klicken Sie noch einmal auf **Herausfinden**.
- **Nur Banken und Behörden öffnen sich.** Lesen Sie [Nur wenige erlaubte Webseiten lassen sich öffnen](allowed-sites-only.de.md).
- **Links steht kein „Offenes Internet“.** Das gibt es nur in Versionen, die neuer als 3.3.3 sind. Ihre Nummer steht ganz unten auf der Seite der App. Neue Versionen erscheinen in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **Etwas anderes.** Lesen Sie [Es funktioniert nicht: Was nun?](it-does-not-work.de.md)

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
