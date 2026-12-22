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

**Il pulsante che ti serve: Trova e verifica**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Sorgenti**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download).
2. Deseleziona **Carica proxy dalle sorgenti**. Così l’app non aggiunge proxy dagli elenchi pubblici.
3. In **Aggiungi il tuo elenco**, incolla i proxy, uno per riga. Per esempio `203.0.113.5:8080` o `socks5://203.0.113.5:1080`. Puoi anche premere **↑ Scegli file TXT**.
4. A sinistra scegli **Scansione** e premi **Avvio rapido**, se non è già aperto.
5. In **A cosa ti serve il proxy?**, scegli **Il mio sito** e scrivi l’indirizzo di un sito che hai il permesso di verificare.
6. Premi **Trova e verifica**. La riga sotto conta i proxy funzionanti.
7. Premi **Copia** per copiarli, oppure apri **Risultati** per vedere la velocità di ognuno.

![La pagina Sorgenti: elenchi pubblici a sinistra e il tuo elenco a destra](../assets/screenshots/sources-dark.png)

## Se non ha funzionato

- **I tuoi proxy richiedono nome utente e password.** Questo elenco non li accetta. Usa [I miei proxy](../personal.md) (in inglese) per aggiungerli.
- **L’app si è fermata a 20.** In **Ferma dopo aver trovato**, inserisci quanti proxy ci sono nel tuo elenco.
- **Non è stato trovato niente.** Apri **Risultati** e scegli **Non riusciti** per vedere i motivi. Se nelle righe non è indicato il protocollo, in **Sorgenti** seleziona **Prova HTTP, SOCKS4 e SOCKS5 per gli indirizzi senza protocollo**.
- **Ci sono indirizzi che non sono tuoi.** L’app ricorda quelli raccolti in precedenza.
- **Non è stato possibile verificare tutto in tempo.** Questa verifica rapida si ferma dopo tre minuti. Per un elenco lungo usa la versione completa nella pagina **Scansione**. Lo spiega [il manuale](../manual.en.md#check) (in inglese).
