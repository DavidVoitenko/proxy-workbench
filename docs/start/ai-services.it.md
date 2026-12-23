---
layout: guide
lang: it
title: "ChatGPT e gli altri servizi di IA non si aprono"
description: "Scegli i servizi che ti servono. L’app cerca un indirizzo che li lasci accedere e si connette."
entrance: open
order: 5
---

# ChatGPT e gli altri servizi di IA non si aprono

[English](ai-services.md)

Un servizio di IA può mostrare la sua pagina e poi rifiutare il tuo paese o il tuo indirizzo. L’app controlla ogni servizio secondo le sue regole: se leggi «non disponibile nel tuo paese», il servizio non è accessibile. L’app conosce ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral.

**Il pulsante che ti serve: Trova un modo e connetti**

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Per i servizi di IA: ChatGPT, Claude, Gemini**.
3. Scegli i servizi che ti servono. ChatGPT, Claude e Gemini sono già selezionati: premi uno per escluderlo. Più servizi scegli, più è difficile trovare un indirizzo che vada bene per tutti.
4. Premi **Controlla da qui**. Se per tutti compare **funziona**, il problema non è la rete e non devi fare altro.
5. Premi **Trova un modo e connetti**. L’app prova prima i tuoi server e ti chiede il permesso prima di usare quelli di altre persone.
6. Aspetta di vedere **Sei connesso** oppure **Attivo, senza server**. L’app si connette solo quando tutti i servizi scelti ti lasciano entrare. Poi apri il servizio e accedi come al solito.

<img src="../assets/screenshots/open/ai-services.webp" alt="Elenco dei servizi di IA con il risultato della verifica" width="440">

## Su un telefono Android

1. In [Workbench VPN](phone-android.it.md), tocca **Altro**, poi **AI services**.
2. Scegli i servizi che ti servono. L’app cerca un server che ti permetta di accedere a tutti e si connette.

## Cosa significano i risultati

- **Funziona.** Il servizio accetta questo indirizzo. L’app non accede al tuo account, quindi non può vedere eventuali limiti.
- **Non disponibile nel paese di questo indirizzo.** Ti serve un server in un altro paese.
- **Questo indirizzo non è accettato.** Il paese va bene, ma il servizio ha bloccato proprio questo indirizzo. Un altro potrebbe funzionare.
- **Il servizio non funziona.** Aspetta e riprova.
- **Non è chiaro.** Apri il servizio nel browser e controlla.

**Da sapere.** Cambiare paese non modifica le condizioni del servizio, che può comunque limitare il tuo account. OpenAI e Anthropic pubblicano gli elenchi dei paesi supportati: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Se non ha funzionato

- **«Nessuno dei modi disponibili nell’app ha aperto questi siti».** Scegli meno servizi e riprova. Il messaggio indica quali hanno rifiutato la connessione.
- **L’app dice «funziona», ma il browser ti chiede se sei una persona.** Confermalo tu nel browser. L’app non lo fa mai al posto tuo.
- **Funzionava, poi ha smesso.** Il servizio ha bloccato l’indirizzo. Premi di nuovo **Trova un modo e connetti**.
- **Succede spesso.** Questi servizi bloccano molti indirizzi gratuiti. [Un tuo proxy](own-proxy.it.md) è più stabile e mantiene lo stesso indirizzo.
- **Preferisci il terminale.** Con il pacchetto Python, `proxy-workbench unblock check` verifica da qui, mentre `proxy-workbench unblock up --auto --for chatgpt --system-proxy` trova una soluzione e connette il browser. Per tutti i servizi, scrivi `ai`. Con l’installer per Windows, il comando è `proxy-workbench-cli`.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
