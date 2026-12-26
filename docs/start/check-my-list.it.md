---
layout: guide
lang: it
title: "Verifica il tuo elenco di proxy"
description: "Incolla il tuo elenco e scopri quali proxy aprono il sito che ti serve."
entrance: proxies
order: 21
---

# Verifica il tuo elenco di proxy

[English](check-my-list.md)

Hai un elenco di proxy e vuoi sapere quali aprono il sito che ti serve.

**Il pulsante che ti serve: Cerca**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Fonti**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Disattiva **Tutti gli elenchi pubblici**. Così l’app non aggiunge proxy dagli elenchi pubblici.
3. Apri **Altre impostazioni**. In **Aggiungi il tuo elenco**, incolla i proxy, uno per riga. Per esempio `203.0.113.5:8080` o `socks5://203.0.113.5:1080`. Puoi anche premere **↑ Scegli file TXT**.
4. A sinistra scegli **Verifica**.
5. Scrivi l’indirizzo di un sito che hai il permesso di verificare.
6. Premi **Cerca**. La riga sotto conta i proxy funzionanti.
7. Premi **Copia** per copiarli, oppure a sinistra scegli **Proxy** per vedere la velocità di ognuno.

![La pagina Fonti: gli elenchi pubblici sono raggruppati e ognuno ha un interruttore](../assets/screenshots/open/sources.webp)

## Proxy che falsificano i siti

Alcuni proxy gratuiti mostrano una copia falsa del sito al posto di quello vero, per leggere quello che scrivi. L’app li cerca da sola: a ogni proxy che ha aperto il tuo sito chiede i certificati di due siti noti. Se ne mostra di falsi, finisce in **Fallito** con il motivo «Falsifica i siti web: mostra un certificato falso». Non usarlo nemmeno per i siti senza password.

## Se non ha funzionato

- **I tuoi proxy richiedono nome utente e password.** Questo elenco non li accetta. Usa [Il mio proxy](own-proxy.it.md) per collegarti tramite questi proxy, oppure [I miei proxy](../proxies/personal.md) (in inglese) per verificarne molti.
- **L’app si è fermata a 20.** Nella pagina **Verifica**, apri **Altre impostazioni** e in **Ferma dopo aver trovato** inserisci quanti proxy ci sono nel tuo elenco.
- **Non è stato trovato niente.** A sinistra scegli **Proxy**, apri **Altre impostazioni** e scegli **Fallito** per vedere i motivi. Se nelle righe non è indicato il protocollo, apri **Altre impostazioni** in **Fonti** e seleziona **Prova HTTP, SOCKS4 e SOCKS5 per gli indirizzi senza protocollo**.
- **Ci sono indirizzi che non sono tuoi.** L’app ricorda quelli raccolti in precedenza.
- **Non è stato possibile verificare tutto in tempo.** Questa verifica rapida si ferma dopo tre minuti. Per un elenco lungo usa il modulo completo in **Altre impostazioni** nella pagina **Verifica**. Lo spiega [il manuale](../program/manual.en.md#check) (in inglese).
- **I nomi a sinistra sono diversi.** È attiva la **Modalità avanzata**. Premi il pulsante in alto per tornare alla vista semplice descritta in questa pagina.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
