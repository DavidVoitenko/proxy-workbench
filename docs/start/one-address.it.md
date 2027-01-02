---
layout: guide
lang: it
title: "Un solo indirizzo per il mio programma"
description: "Inserisci un indirizzo nel programma: l’app cambia i proxy che ci sono dietro."
entrance: proxies
order: 22
---

# Un solo indirizzo per il mio programma

[English](one-address.md)

Questa guida serve per un programma con impostazioni proxy proprie. Per i siti nel browser è più facile [premere un pulsante](connect.it.md). Proxy Workbench ti dà un solo indirizzo. Inseriscilo una volta: ogni nuova connessione passa dal proxy funzionante successivo e quelli che non funzionano vengono saltati.

Prima [trova proxy gratuiti](find-free-proxies.it.md) o [verifica il tuo elenco](check-my-list.it.md): all’app ne serve almeno uno funzionante.

**Il pulsante che ti serve: Copia**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Gateway**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). In alto vedi **Attivo** e sotto un indirizzo, di solito `127.0.0.1:8899`.
2. Vedi **Spento**? Accendi l’interruttore accanto.
3. Premi **Copia** accanto all’indirizzo.
4. Apri le impostazioni proxy del programma e scegli **SOCKS5** o **HTTP**. Di solito funzionano entrambi.
5. Il programma ha un solo campo per tutto? Incolla quello che hai copiato al passaggio 3: nome utente e password sono già inclusi. Ha più campi? Inserisci l’indirizzo `127.0.0.1` e la porta `8899`, oppure i valori mostrati dall’app, e copia il nome utente e la password dalla stessa pagina. Senza questi dati l’indirizzo non funziona.
6. Nel programma apri una pagina qualsiasi che mostra il tuo indirizzo IP. Non dovrebbe essere il tuo.

![La pagina con l’indirizzo da usare nei programmi](../assets/screenshots/open/gateway.webp)

Lascia Proxy Workbench in funzione mentre usi il programma. Puoi chiudere la pagina nel browser. L’indirizzo è accessibile solo da questo computer. La password resta la stessa dopo il riavvio, quindi la inserisci una volta sola. Qualcun altro la conosce? Premi **Nuova password** accanto e inserisci quella nuova nel programma.

**Da sapere.** I proxy gratuiti sono gestiti da sconosciuti. Non impostare questo indirizzo nel browser che usi tutti i giorni e non aprire la posta o la banca tramite questo proxy.

## Quando ti serve di più

- **Un altro indirizzo quando c’è un errore, ogni pochi minuti o appena lo chiedi.** Vedi [Cambia automaticamente l’uscita](../gateway/exit-rotation.md).
- **Lo stesso indirizzo per un po’.** Inserisci un nome di sessione nel campo del nome utente. Vedi [il manuale](../program/manual.en.md#gateway) (in inglese).
- **Una porta per ogni paese o attività.** Vedi [Porte per gruppi](../gateway/group-ports.md) (in inglese).
- **Aggiungere anche proxy tuoi o a pagamento.** Aggiungili in [I miei proxy](../proxies/personal.md) e attivali [nelle stesse impostazioni](../gateway/exit-rotation.md).

## Se non ha funzionato

- **«Proxy nel pool» indica 0.** Lo trovi in **Altre impostazioni**. Al momento non funziona nessun proxy: ripeti la ricerca o la verifica.
- **Il programma non riesce proprio a connettersi.** Confronta l’indirizzo, la porta, il nome utente e la password con quelli mostrati nell’app e controlla che **Gateway** sia attivo. Prova l’altro tipo, HTTP o SOCKS5.
- **Alcuni siti si aprono e altri no.** Un proxy che apre un sito potrebbe essere bloccato da un altro. Verifica i proxy sul sito che ti serve.
- **Il tuo programma è uno script.** Vedi gli esempi pronti per [diversi linguaggi](../automation/clients-other-languages.md) (in inglese) o [collegalo all’API](api-mcp-n8n.it.md).
- **I nomi a sinistra sono diversi.** È attiva la modalità **Avanzato**. Premi la voce in alto per tornare a **Semplice**, la vista descritta qui.
- **Vuoi tornare alla situazione di prima.** Disattiva il proxy nelle impostazioni del programma.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
