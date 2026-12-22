---
layout: guide
lang: de
title: "ChatGPT und andere KI-Dienste lassen sich nicht öffnen"
description: "Wählen Sie die gewünschten Dienste aus. Die App sucht einen Weg, über den sie Sie wirklich hereinlassen, und verbindet Sie."
entrance: open
order: 5
---

# ChatGPT und andere KI-Dienste lassen sich nicht öffnen

[English](ai-services.md)

Ein KI-Dienst kann seine Seite anzeigen und trotzdem Ihr Land oder Ihre Adresse ablehnen. Die App prüft jeden Dienst nach dessen eigenen Regeln. Eine Seite mit dem Hinweis „in Ihrem Land nicht verfügbar“ gilt also nicht als geöffnet. Die App kennt ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney und Mistral.

**Diesen Knopf brauchen Sie: Weg finden und verbinden**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **KI-Dienste öffnen**.
3. Wählen Sie die gewünschten Dienste aus. Nur die, die Sie brauchen: Je mehr Sie auswählen, desto schwieriger ist es, eine Adresse für alle zu finden.
4. Klicken Sie auf **Von hier prüfen**. Steht überall **Funktioniert**, liegt es nicht am Netz und Sie müssen nichts weiter tun.
5. Klicken Sie auf **Weg finden und verbinden**. Die App versucht es zuerst mit Ihren eigenen Servern. Bevor sie fremde Server nutzt, fragt sie Sie.
6. Warten Sie, bis bei jedem ausgewählten Dienst **Funktioniert** steht. Öffnen Sie ihn dann und melden Sie sich wie gewohnt an.

<img src="../assets/screenshots/open/ai-services.webp" alt="Die Liste der KI-Dienste mit den Prüfergebnissen" width="440">

## Was die Ergebnisse bedeuten

- **Funktioniert.** Der Dienst lässt diese Adresse zu. Die App meldet sich nicht an und kann deshalb die Beschränkungen Ihres Kontos nicht sehen.
- **Im Land dieser Adresse nicht verfügbar.** Sie brauchen einen Server in einem anderen Land.
- **Diese Adresse wird abgelehnt.** Das Land ist in Ordnung, aber der Dienst hat genau diese Adresse gesperrt. Mit einer anderen klappt es vielleicht.
- **Der Dienst selbst ist nicht erreichbar.** Warten Sie und versuchen Sie es später noch einmal.
- **Nicht eindeutig.** Öffnen Sie den Dienst im Browser und sehen Sie nach.

**Gut zu wissen.** Ein anderes Land ändert die Nutzungsbedingungen des Dienstes nicht. Der Dienst kann Ihr Konto trotzdem beschränken. OpenAI und Anthropic veröffentlichen Listen unterstützter Länder: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Wenn es nicht geklappt hat

- **„Kein Server hat alle gewünschten Seiten geöffnet.“** Wählen Sie weniger Dienste aus und versuchen Sie es erneut. In der Liste sehen Sie, welcher Dienst abgelehnt hat.
- **Die App meldet „Funktioniert“, aber der Browser fragt, ob Sie ein Mensch sind.** Bestätigen Sie das selbst im Browser. Die App übernimmt das nie für Sie.
- **Es ging erst und dann nicht mehr.** Der Dienst hat die Adresse gesperrt. Klicken Sie noch einmal auf **Weg finden und verbinden**.
- **Das passiert oft.** Diese Dienste sperren viele kostenlose Adressen. [Ein eigener Server oder Proxy](i-have-a-key.de.md) ist zuverlässiger, und seine Adresse bleibt gleich.
- **Sie arbeiten lieber im Terminal.** `proxy-workbench unblock check` prüft die Verbindung von hier. `proxy-workbench unblock up --auto --for chatgpt` sucht einen Weg. Für alle Dienste geben Sie `ai` ein.
