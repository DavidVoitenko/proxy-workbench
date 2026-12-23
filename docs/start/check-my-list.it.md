---
layout: guide
lang: it
title: "Verificare il mio elenco di proxy"
description: "Incolla il tuo elenco e scopri quali proxy aprono il sito che ti serve."
entrance: proxies
order: 13
---

# Verificare il mio elenco di proxy

[English](check-my-list.md)

Hai un elenco di proxy e vuoi sapere quali aprono il sito che ti serve.

**Il pulsante che ti serve: Trova e verifica**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Sorgenti**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download) (in inglese).
2. Togli la spunta da **Carica proxy dalle sorgenti**. Ora l’app non aggiunge niente dagli elenchi pubblici.
3. Sotto **Aggiungi il tuo elenco** incolla i tuoi proxy, uno per riga. Sono fatti così: `203.0.113.5:8080` o `socks5://203.0.113.5:1080`. Puoi anche premere **↑ Scegli file TXT**.
4. A sinistra scegli **Scansione** e premi **Avvio rapido**, se non è già aperto.
5. In **A cosa serve il proxy?** scegli **Il mio sito** e scrivi l’indirizzo di un sito su cui hai il permesso di fare prove.
6. In **Ferma dopo aver trovato** scrivi quanti proxy ci sono nel tuo elenco. Altrimenti l’app si ferma a 20.
7. Premi **Trova e verifica**. La riga sotto conta i proxy che funzionano.
8. Premi **Copia** per prenderli, oppure **Risultati** per vedere la velocità di ognuno.

![La pagina Sorgenti: a sinistra gli elenchi pubblici, a destra il tuo elenco](../assets/screenshots/sources-dark.png)

## Se non ha funzionato

- **I tuoi proxy hanno un nome utente e una password.** Questo elenco non li accetta. Usa invece [I miei proxy](../personal.md) (in inglese).
- **Non è stato trovato niente.** Apri **Risultati** e scegli **Fallito** per vedere i motivi. Se nelle righe non c’è il protocollo, metti la spunta su **Prova HTTP, SOCKS4 e SOCKS5 per gli indirizzi senza protocollo** in **Sorgenti**.
- **Ci sono indirizzi che non sono tuoi.** L’app ricorda quello che ha raccolto prima.
- **L’app non ha fatto in tempo a verificare tutto.** Questa verifica rapida si ferma dopo tre minuti. Per un elenco lungo usa il modulo completo nella pagina **Scansione**. Lo spiega [il manuale](../manual.en.md#check) (in inglese).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
