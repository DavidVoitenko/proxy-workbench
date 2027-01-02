---
layout: guide
lang: it
title: "Proxy per Janitor AI: indirizzo del modello, non un proxy di rete"
description: "Perché i proxy IP:porta non vanno nella scheda Proxy di Janitor AI e cosa inserire invece."
entrance: open
order: 6.5
---

# Proxy per Janitor AI: indirizzo del modello, non un proxy di rete

[English](janitor-ai-proxy.md)

Hai cercato un "proxy per Janitor AI" e hai trovato indirizzi `IP:port`, oppure hai incollato l’indirizzo `127.0.0.1` di Proxy Workbench nella scheda **Proxy** di Janitor AI e hai ricevuto un errore.

In Janitor AI (**API Settings → Proxy**), la parola **Proxy** indica un **indirizzo API di un modello IA compatibile con OpenAI** (un URL `https://` di un servizio di modelli come OpenRouter), non un proxy di rete HTTP o SOCKS5.

1. Tieni separato l’accesso alla rete dall’URL del modello. Se il sito Janitor AI non si apre nella tua rete, connetti prima il browser con [un pulsante](connect.it.md) in Proxy Workbench. **Non** incollare `127.0.0.1` né un proxy di rete nelle impostazioni di Janitor AI.
2. Scegli un fornitore ufficiale di modelli IA con API di chat compatibile con OpenAI (per esempio [OpenRouter](https://openrouter.ai/) o un altro servizio di cui ti fidi) e crea una chiave API nel tuo account. Tieni privata questa chiave.
3. Copia il **Model Name** esatto (ID del modello) dall’elenco dei modelli del fornitore senza cambiare neppure un carattere.
4. In una chat di Janitor AI, apri il menu → **API Settings → Proxy**, aggiungi una configurazione e compila:
   - **Model Name**: l’ID esatto del modello del passo 3.
   - **Proxy URL** (API URL): l’endpoint per le chat del fornitore (per OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, senza nulla in più dopo).
   - **API Key**: la tua chiave API del passo 2.
5. Premi **Save Settings** e **ricarica la scheda del browser** (`F5`). Senza ricaricare, Janitor AI potrebbe ignorare le nuove impostazioni.

## Se non ha funzionato

- **Errore `401` o `403`.** Incolla di nuovo la chiave API senza spazi extra e controlla che sia attiva nel tuo account presso il fornitore.
- **Errore `404` o modello non trovato.** Assicurati che l’URL termini con `/chat/completions` (per OpenRouter) e che l’ID del modello coincida esattamente con quello nella pagina del fornitore.
- **Errore `429` (limite di richieste).** I piani gratuiti dei modelli hanno limiti severi; aspetta un po’ o scegli un altro ID del modello.
- **Il sito Janitor AI stesso non si apre.** Vedi [ChatGPT e altri servizi di IA](ai-services.it.md) oppure [Un sito o un’app di messaggistica non si apre](site-does-not-open.it.md). Non inviare mai chiavi API a pagamento attraverso proxy gratuiti non affidabili ([È sicuro?](is-it-safe.it.md)).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
