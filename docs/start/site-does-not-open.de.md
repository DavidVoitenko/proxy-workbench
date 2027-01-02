---
layout: guide
lang: de
title: "Eine Webseite oder ein Messenger lässt sich nicht öffnen"
description: "Geben Sie die Adresse ein, finden Sie heraus, was im Weg steht, und erhalten Sie einen Knopf, der helfen kann."
entrance: both
order: 2
---

# Eine Webseite oder ein Messenger lässt sich nicht öffnen

[English](site-does-not-open.md)

Geben Sie die Adresse ein. Die App findet heraus, was im Weg steht, und bietet einen Knopf an, der helfen kann.

**Der Knopf, den Sie brauchen: Herausfinden, warum sich eine Seite nicht öffnet**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Auf einem Android-Handy öffnen Sie [Workbench VPN](phone-android.de.md), tippen auf **Mehr** und dann auf **Eine Seite öffnet sich nicht?** Geben Sie die Website ein und tippen Sie auf **Prüfen**. Die App sagt Ihnen, was Sie tun können.
2. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Herausfinden, warum sich eine Seite nicht öffnet**.
3. Geben Sie die Website ein, zum Beispiel `example.org`. Bei einem Messenger geben Sie dessen Website ein: `whatsapp.com`, `signal.org` oder `discord.com`. Für Telegram gibt es [einen eigenen Knopf](telegram.de.md).
4. Klicken Sie auf **Herausfinden**. Nach kurzer Zeit wird der Grund in einfachen Worten angezeigt, zum Beispiel **Ihr Netz sperrt diese Webseite**.
5. Klicken Sie auf den großen grünen Knopf darunter, zum Beispiel **Über einen Server öffnen**.
6. Laden Sie die Website neu.

<img src="../assets/screenshots/open/why-result.webp" alt="Der Grund, warum sich eine Website nicht öffnen lässt, und ein grüner Knopf, der helfen kann" width="440">

## Welcher Knopf angezeigt werden kann

- **Über einen Server öffnen.** Die Website wird hier blockiert. Die App verbindet Sie und öffnet sie.
- **Website ohne Server öffnen**, unter **Andere Wege**. Die App sucht nach einem kostenlosen Weg an der Sperre vorbei, ohne Server dazwischen. Dann sieht die Website Ihre eigene Adresse.
- **IP-Adresse wechseln** oder **Wege ohne eigenen Server**, falls Sie keinen haben. Mit dem Netzwerk ist alles in Ordnung. Die Website selbst lehnt Sie ab. Eine andere Adresse kann helfen.

**Gut zu wissen.** Um eine Website zu prüfen, ruft die App sie von Ihrem Computer aus auf. Ihr Netzwerk sieht diese Anfrage wie jeden anderen Besuch.

## Wenn es nicht funktioniert

- **„Die Website lässt sich von hier öffnen.“** Ihr Netzwerk blockiert sie nicht. Laden Sie die Seite neu oder schalten Sie Browser-Erweiterungen aus.
- **Die Website öffnet sich, aber der Messenger nicht.** Ein Messenger nutzt auch andere Adressen. Klicken Sie auf [**Verbinden**](connect.de.md).
- **„Das ist eine Vermutung.“** Manche Prüfungen haben keine Antwort erhalten. Warten Sie eine Minute und klicken Sie noch einmal auf **Herausfinden**.
- **Nur wenige Websites öffnen sich, zum Beispiel Banken.** Lesen Sie [Es öffnen sich nur erlaubte Websites](allowed-sites-only.de.md).
- **Ein KI-Dienst lehnt Sie ab.** Siehe [ChatGPT und andere KI-Dienste](ai-services.de.md).
- **Etwas anderes funktioniert nicht.** Lesen Sie [Es funktioniert nicht: Was nun?](it-does-not-work.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
