---
layout: guide
lang: de
title: "ChatGPT und andere KI-Dienste lassen sich nicht öffnen"
description: "Wählen Sie die gewünschten Dienste aus. Die App sucht nach einem Weg, über den sie Sie wirklich hereinlassen, und verbindet Sie."
entrance: open
order: 6
---

# ChatGPT und andere KI-Dienste lassen sich nicht öffnen

[English](ai-services.md)

Ein KI-Dienst kann seine Seite anzeigen und trotzdem Ihr Land oder Ihre Adresse ablehnen. Die App prüft jeden Dienst nach dessen eigenen Regeln. Eine Seite mit dem Hinweis „in Ihrem Land nicht verfügbar“ gilt also nicht als geöffnet. Die App kennt ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney und Mistral.

**Diesen Knopf brauchen Sie: Weg finden und verbinden**

## Am Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Für KI-Dienste: ChatGPT, Claude, Gemini**.
3. Wählen Sie nur die Dienste aus, die Sie brauchen, und klicken Sie auf **Von hier prüfen**. Steht überall **funktioniert**, liegt es nicht am Netz.
4. Klicken Sie auf **Weg finden und verbinden**. Die App versucht es zuerst mit Ihren eigenen Servern und fragt, bevor sie fremde Server nutzt.
5. Warten Sie, bis **Sie sind verbunden** oder **Eingeschaltet, ohne Server** angezeigt wird. Öffnen Sie den Dienst und melden Sie sich wie gewohnt an.

Nachdem Sie öffentlichen Servern zugestimmt haben, liest die App auch `opens.json` neben der Serverliste (höchstens einmal alle drei Stunden; älter als 24 Stunden wird ignoriert). Unter ChatGPT, Claude, Gemini und Copilot zeigt sie, in wie vielen Ländern der Dienst funktioniert, zum Beispiel **Öffnet in 53 von 55 Ländern**. Lehnt ein gewähltes Land einen Ihrer Dienste ab, schlägt sie andere Länder vor und bietet einen Knopf zum Wechseln an. Bei der Suche werden Länder, in denen alle gewählten Dienste geöffnet haben, zuerst getestet, unbekannte danach und abgelehnte zuletzt. Jeder Server wird vor der Nutzung trotzdem geprüft, und ein selbst gewähltes Land steht immer an erster Stelle.

<img src="../assets/screenshots/open/ai-services.de.webp" alt="Die Liste der KI-Dienste mit den Prüfergebnissen" width="440">

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md) und tippen Sie auf **Mehr**, dann auf **Für KI-Dienste**.
2. Wählen Sie die gewünschten Dienste aus. Die App sucht einen Server, über den Sie alle erreichen können, und verbindet sich.

## Was die Ergebnisse bedeuten

- **Funktioniert.** Der Dienst lässt diese Adresse zu. Die App meldet sich nicht an und kann deshalb die Beschränkungen Ihres Kontos nicht sehen.
- **Im Land dieser Adresse nicht verfügbar.** Sie brauchen einen Server in einem anderen Land.
- **Diese Adresse wird abgelehnt.** Das Land ist in Ordnung, aber der Dienst hat genau diese Adresse gesperrt. Mit einer anderen klappt es vielleicht.
- **Der Dienst selbst ist nicht erreichbar.** Warten Sie und versuchen Sie es später noch einmal.
- **Nicht eindeutig.** Öffnen Sie den Dienst im Browser und sehen Sie nach.

**Gut zu wissen.** Ein anderes Land ändert die Nutzungsbedingungen des Dienstes nicht. Der Dienst kann Ihr Konto trotzdem beschränken. OpenAI und Anthropic veröffentlichen Listen unterstützter Länder: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Wenn es nicht geklappt hat

- **„Über keinen verfügbaren Weg der App ließen sich alle gewünschten Seiten öffnen.“** Wählen Sie weniger Dienste aus und versuchen Sie es erneut. Die Meldung nennt die Dienste, die nicht erreichbar waren.
- **Die App meldet „funktioniert“, aber der Browser fragt, ob Sie ein Mensch sind.** Bestätigen Sie das selbst im Browser. Die App übernimmt das nie für Sie.
- **Es ging erst und dann nicht mehr.** Der Dienst hat die Adresse gesperrt. Klicken Sie noch einmal auf **Weg finden und verbinden**.
- **Das passiert oft.** Diese Dienste sperren viele kostenlose Adressen. [Ein eigener Proxy](own-proxy.de.md) ist zuverlässiger, und seine Adresse bleibt gleich.
- **Sie arbeiten lieber im Terminal.** Mit dem Python-Paket prüft `proxy-workbench unblock check` die Verbindung von hier (und zeigt dieselben Länderzahlen und Vorschläge, wenn eine aktuelle `opens.json` gespeichert ist). `proxy-workbench unblock up --auto --for chatgpt --system-proxy` sucht einen Weg und verbindet den Browser. Für alle Dienste geben Sie `ai` ein. Mit dem Windows-Installer lautet der Befehl `proxy-workbench-cli`.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
