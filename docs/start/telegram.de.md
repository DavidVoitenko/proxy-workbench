---
layout: guide
lang: de
title: "Telegram auf dem Computer zurückholen"
description: "Holen Sie Ihre Telegram-Nachrichten ohne Schlüssel und ohne Server zurück. Das klappt, solange die App läuft."
entrance: open
order: 4
---

# Telegram auf dem Computer zurückholen

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Sie brauchen keinen Schlüssel und keinen Server. Die App leitet Telegram über die Adresse, die auch die Website von Telegram benutzt. Es steht also kein fremder Server dazwischen. Telegram verschlüsselt Ihre Nachrichten selbst, wie immer. Dieser Weg ist für Nachrichten. Für Anrufe brauchen Sie [einen Schlüssel](i-have-a-key.de.md).

**Diesen Knopf brauchen Sie: Für Telegram einschalten**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Klicken Sie beim ersten Mal auf **Gesperrte Webseiten öffnen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download) (auf Englisch).
2. Klicken Sie auf **Wege ohne eigenen Schlüssel** und dann auf **Telegram**.
3. Klicken Sie auf **Für Telegram einschalten**. Auf dem Knopf steht danach **In Telegram öffnen**.
4. Klicken Sie auf **In Telegram öffnen**. Wenn der Browser fragt, ob er Telegram öffnen soll, stimmen Sie zu.
5. Telegram zeigt ein kleines Fenster zu einem Proxy-Server mit der Adresse `127.0.0.1`. Das ist Ihr eigener Computer. Klicken Sie auf **Mit Proxy verbinden**. Nach ein paar Sekunden kommen in Ihren Chats wieder neue Nachrichten an.

<!-- screenshot: ../assets/screenshots/open/telegram-on.png | alt: Telegram ist eingeschaltet, zu sehen ist der Knopf „In Telegram öffnen“ -->

Proxy Workbench fragt nie nach einem Code oder Passwort für Ihr Telegram-Konto.

Lassen Sie die App laufen, solange Sie Telegram benutzen. Die Seite der App im Browser dürfen Sie schließen: Die App arbeitet weiter, bis Sie in ihrem Menü neben der Uhr **Beenden** (Quit) wählen. Das Ganze gilt nur für Telegram auf diesem Computer. Für das Handy siehe [Android](phone-android.de.md) oder [iPhone](phone-iphone.de.md).

## Wenn Sie es nicht mehr brauchen

Öffnen Sie in Telegram **Einstellungen → Erweitert → Verbindungsart** und wählen Sie **Proxy deaktivieren**. Wenn Sie Proxy Workbench löschen und diesen Schritt vergessen, sucht Telegram weiter danach und verbindet sich nicht.

## Wenn es nicht geklappt hat

- **Telegram versucht ständig, sich zu verbinden.** Klicken Sie in der App auf **Ausschalten**, dann wieder auf **Für Telegram einschalten** und **In Telegram öffnen**.
- **Telegram geht nicht mehr, seit Sie die App geschlossen haben.** Starten Sie die App wieder oder schalten Sie den Proxy aus, wie oben beschrieben.
- **Nichts hilft.** Vielleicht sperrt Ihr Netz auch die Website von Telegram. Dann brauchen Sie [einen Schlüssel](i-have-a-key.de.md) oder [einen anderen Weg ohne Schlüssel](no-key.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
