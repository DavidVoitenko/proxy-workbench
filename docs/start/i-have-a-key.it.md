---
layout: guide
lang: it
title: "Ho una chiave: come connettersi"
description: "Incolla la chiave che ti hanno dato, premi un pulsante e apri i siti bloccati."
entrance: open
order: 2
---

# Ho una chiave: come connettersi

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Una chiave è una riga di testo che permette al tuo computer di usare un server in un altro paese. I siti bloccati si aprono passando da quel server. La chiave si riceve da un servizio VPN, da un amico o da [un tuo server](own-server.it.md).

**Il pulsante che ti serve: Connetti**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet aperto**. La prima volta premi **Aprire siti bloccati**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download) (in inglese).
2. Copia tutta la chiave, dalla prima lettera all’ultima. Comincia con `vless://`, `ss://`, `trojan://` o qualcosa di simile.
3. Incollala nel riquadro grande e premi **Aggiungi una chiave**. Compare un grande pulsante verde. Va bene anche un proxy, così come l’ha scritto il venditore: `indirizzo:porta:login:password`, una tabella o righe come «Login: …».
4. Premi quel pulsante. C’è scritto **Connetti**. La prima volta c’è scritto **Scarica e connetti**: l’app scarica una sua parte che manca, circa 20 MB. È normale.
5. Aspetta la scritta **Connesso. Puoi aprire i siti**.
6. Apri il sito che prima non si apriva.

<!-- screenshot: ../assets/screenshots/open/key-connected.it.png | alt: L’app dice: Connesso. Puoi aprire i siti -->

**Hai finito? Premi sempre Disconnetti.** Mentre la connessione è attiva, l’app cambia le impostazioni di rete del computer. Se internet non funziona più dopo un arresto improvviso o un’interruzione di corrente, avvia l’app: rimette a posto le impostazioni. Se vedi **Ripristina le impostazioni**, premi quel pulsante. Fotografa questo paragrafo: senza internet non puoi aprirlo. Hai chiuso l’app senza disconnetterti? Al prossimo avvio si ricollega da sola.

> Il proprietario del server può vedere quali siti apri. Usa solo chiavi di persone e servizi di cui ti fidi.
>
> Questo progetto non vende e non distribuisce chiavi. Per darti una chiave, a nessuno serve un codice arrivato via SMS o la password della tua banca. Chi te li chiede è un truffatore.

## Se non ha funzionato

- **Ti hanno dato un link che comincia con `https://`.** Se te l’hanno dato come chiave, è un abbonamento: incollalo allo stesso modo, contiene più chiavi insieme. L’indirizzo di un sito normale qui non va bene.
- **«Non sembra una chiave».** Manca un pezzo della riga. Copiala di nuovo.
- **«Nessuna chiave ha risposto».** Il server è spento o bloccato. Chiedi un’altra chiave o [scopri cosa blocca la rete](site-does-not-open.it.md).
- **«Il componente per la connessione non è stato scaricato».** Arriva da GitHub, che la tua rete potrebbe bloccare. Prova un’altra rete, per esempio la rete mobile del telefono.
- **Il Mac ti chiede la password.** Alcuni Mac lo fanno prima di cambiare le impostazioni di rete. La finestra è del sistema e l’app non vede la password.
- **Una banca o un servizio pubblico non si apre.** Premi **Disconnetti** mentre lo usi. Per non doverlo rifare la prossima volta, apri **Chiavi e impostazioni**, poi **Quali siti passano dalla connessione**. Scegli **Tutti tranne**, scrivi il sito e premi **Salva**.
- **Un programma continua a non aprire niente.** La parola «Connesso» vale per i browser e per la maggior parte dei programmi. Alcuni ignorano le impostazioni del computer e vanno su internet senza passare dalla chiave, come prima. Apri **Dettagli**, copia l’**Indirizzo locale** che trovi lì e scrivilo nelle impostazioni proxy di quel programma.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
