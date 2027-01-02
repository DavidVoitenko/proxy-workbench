---
layout: guide
lang: it
title: "ChatGPT e gli altri servizi di IA non si aprono"
description: "Scegli i servizi che ti servono. L’app cerca un modo per farti accedere e si connette."
entrance: open
order: 6
---

# ChatGPT e gli altri servizi di IA non si aprono

[English](ai-services.md)

Un servizio di IA può mostrare la sua pagina e comunque rifiutare il tuo paese o il tuo indirizzo. L’app controlla ogni servizio secondo le sue regole, quindi una pagina con scritto «non disponibile nel tuo paese» non conta come aperta. L’app conosce ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral.

**Il pulsante che ti serve: Trova un modo e connetti**

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Per i servizi di IA: ChatGPT, Claude, Gemini**.
3. Scegli solo i servizi che ti servono e premi **Controlla da qui**. Se tutti indicano **funziona**, il problema non è la rete.
4. Premi **Trova un modo e connetti**. L’app prova prima i tuoi server e ti chiede il permesso prima di usare quelli di altre persone.
5. Aspetta **Sei connesso** oppure **Attivo, senza server**, poi apri il servizio e accedi come al solito.

Dopo che hai acconsentito ai server pubblici, l’app legge anche `opens.json` accanto all’elenco dei server (al massimo una volta ogni tre ore; viene ignorato se è più vecchio di 24 ore). Sotto ChatGPT, Claude, Gemini e Copilot mostra quanti paesi li fanno accedere, per esempio **Si apre in 53 paesi su 55**. Quando un paese scelto rifiuta uno dei tuoi servizi, suggerisce altri paesi e offre un pulsante per cambiare. Durante una ricerca, vengono provati prima i paesi in cui tutti i servizi scelti si sono aperti, poi quelli sconosciuti e per ultimi quelli che hanno rifiutato. Ogni server viene comunque verificato prima dell’uso e un paese scelto da te ha sempre la precedenza.

<img src="../assets/screenshots/open/ai-services.it.webp" alt="Elenco dei servizi di IA con il risultato della verifica" width="440">

## Su un telefono Android

1. In [Workbench VPN](phone-android.it.md), tocca **Altro**, poi **Per i servizi di IA**.
2. Scegli i servizi che ti servono. L’app cerca un server che ti permetta di accedere a tutti e si connette.

## Cosa significano i risultati

- **Funziona.** Il servizio accetta questo indirizzo. L’app non accede al tuo account, quindi non può vedere eventuali limiti.
- **Non disponibile nel paese di questo indirizzo.** Ti serve un server in un altro paese.
- **Rifiuta questo indirizzo.** Il paese va bene, ma il servizio ha bloccato proprio questo indirizzo. Un altro potrebbe funzionare.
- **Il servizio stesso non funziona.** Aspetta e riprova.
- **Non è chiaro.** Apri il servizio nel browser e controlla.

**Da sapere.** Cambiare paese non modifica le condizioni del servizio, che può comunque limitare il tuo account. OpenAI e Anthropic pubblicano gli elenchi dei paesi supportati: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Se non ha funzionato

- **«Questi siti non si sono aperti con nessun modo disponibile».** Scegli meno servizi e riprova. Il messaggio indica quali hanno rifiutato la connessione.
- **L’app dice «funziona», ma il browser ti chiede se sei una persona.** Confermalo tu nel browser. L’app non lo fa mai al posto tuo.
- **Funzionava, poi ha smesso.** Il servizio ha bloccato l’indirizzo. Premi di nuovo **Trova un modo e connetti**.
- **Succede spesso.** Questi servizi bloccano molti indirizzi gratuiti. [Un tuo proxy](own-proxy.it.md) è più stabile e mantiene lo stesso indirizzo.
- **Preferisci il terminale.** Con il pacchetto Python, `proxy-workbench unblock check` verifica da qui (e mostra gli stessi conteggi per paese e gli stessi suggerimenti quando è salvato un `opens.json` recente), mentre `proxy-workbench unblock up --auto --for chatgpt --system-proxy` trova una soluzione e connette il browser. Per tutti i servizi, scrivi `ai`. Con l’installer per Windows, il comando è `proxy-workbench-cli`.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
