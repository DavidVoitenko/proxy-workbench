---
layout: guide
lang: de
title: "Proxy für Janitor AI: eine Modelladresse, kein Netzwerk-Proxy"
description: "Warum IP:Port-Proxys nicht in den Reiter Proxy von Janitor AI passen und was Sie stattdessen eintragen."
entrance: open
order: 6.5
---

# Proxy für Janitor AI: eine Modelladresse, kein Netzwerk-Proxy

[English](janitor-ai-proxy.md)

Sie haben nach einem „Proxy für Janitor AI“ gesucht und `IP:port`-Adressen erhalten, oder Sie haben die Adresse `127.0.0.1` aus Proxy Workbench im Reiter **Proxy** von Janitor AI eingefügt und einen Fehler bekommen.

In Janitor AI (**API Settings → Proxy**) steht das Wort **Proxy** für eine **OpenAI-kompatible API-Adresse eines KI-Modells** (eine `https://`-Adresse eines Modelldienstes wie OpenRouter), nicht für einen HTTP- oder SOCKS5-Netzwerk-Proxy.

1. Trennen Sie den Netzzugang von der Modelladresse. Wenn die Janitor-AI-Website in Ihrem Netz gar nicht erst aufgeht, verbinden Sie Ihren Browser in Proxy Workbench zuerst mit [einem Knopf](connect.de.md). Fügen Sie `127.0.0.1` oder einen Netzwerk-Proxy **nicht** in die Einstellungen von Janitor AI ein.
2. Wählen Sie einen offiziellen KI-Modellanbieter mit OpenAI-kompatibler Chat-Completions-API (zum Beispiel [OpenRouter](https://openrouter.ai/) oder einen anderen Dienst Ihres Vertrauens) und erstellen Sie dort im Konto einen API-Schlüssel. Halten Sie diesen Schlüssel geheim.
3. Kopieren Sie die genaue Modell-ID (**Model Name**) aus der Modellliste des Anbieters, ohne ein einziges Zeichen zu verändern.
4. Öffnen Sie in einem Janitor-AI-Chat das Menü → **API Settings → Proxy**, fügen Sie eine Konfiguration hinzu und füllen Sie die Felder aus:
   - **Model Name**: die genaue Modell-ID aus Schritt 3.
   - **Proxy URL** (API URL): die Chat-Completions-Adresse des Anbieters (für OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, ohne etwas Zusätzliches dahinter).
   - **API Key**: Ihr API-Schlüssel aus Schritt 2.
5. Klicken Sie auf **Save Settings** und **laden Sie den Browser-Tab neu** (`F5`). Ohne Neuladen übernimmt Janitor AI die neuen Einstellungen möglicherweise nicht.

## Wenn es nicht geklappt hat

- **Fehler `401` oder `403`.** Fügen Sie den API-Schlüssel ohne zusätzliche Leerzeichen neu ein und prüfen Sie, ob er in Ihrem Anbieterkonto aktiv ist.
- **Fehler `404` oder Modell nicht gefunden.** Prüfen Sie, ob die Adresse auf `/chat/completions` endet (für OpenRouter) und die Modell-ID genau mit der Seite des Anbieters übereinstimmt.
- **Fehler `429` (Anfragelimit).** Kostenlose Modellstufen haben strenge Anfragelimits. Warten Sie kurz oder wählen Sie eine andere Modell-ID.
- **Die Janitor-AI-Seite selbst öffnet sich nicht.** Siehe [ChatGPT und andere KI-Dienste](ai-services.de.md) oder [Eine Website oder ein Messenger öffnet sich nicht](site-does-not-open.de.md). Senden Sie bezahlte API-Schlüssel niemals über nicht vertrauenswürdige kostenlose Proxys ([Wie sicher ist das?](is-it-safe.de.md)).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
