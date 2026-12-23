---
layout: guide
lang: it
title: "Non ho né una chiave né un server"
description: "Apri gratis un sito bloccato, senza chiave, senza server e senza account."
entrance: open
order: 3
---

# Non ho né una chiave né un server

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

L’app prova ad aprire il sito da sola, senza chiave e senza server di altri. È gratis. Con alcuni blocchi funziona, con altri no: bisogna provare.

**Il pulsante che ti serve: Cerca un modo**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet aperto**. La prima volta premi **Aprire siti bloccati**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download) (in inglese).
2. Premi **Non ho una chiave**. Si apre un elenco di modi.
3. Premi **Apri un sito senza server** e scrivi l’indirizzo del sito.
4. Premi **Cerca un modo**. L’app prova diversi modi, uno dopo l’altro. Se uno funziona, vedi un messaggio che comincia con **Attivo.** Contiene dei numeri: non ti servono.
5. Sotto il messaggio premi **Usa per il browser e la maggior parte dei programmi**. La prima volta l’app scarica una sua parte che manca, circa 20 MB.
6. Aspetta la scritta **Connesso. Puoi aprire i siti**, poi apri il sito.

<!-- screenshot: ../assets/screenshots/open/no-key-found.it.png | alt: L’app ha trovato un modo per aprire il sito e mostra il pulsante Usa per il browser e la maggior parte dei programmi -->

Ti serve anche un altro sito? Ripeti per quello i passaggi da 3 a 5. Tutti gli altri siti si aprono direttamente, come prima. Quando hai finito, premi **Disconnetti**.

**Cosa non nasconde.** I siti vedono ancora il tuo indirizzo IP e il tuo provider vede dove vai. L’indirizzo IP è il numero della tua connessione. Fa capire qual è il provider e più o meno la città, non la tua via.

*Per i curiosi:* molti blocchi riconoscono un sito dal nome. L’app invia il nome a pezzi e alcuni filtri non se ne accorgono.

## Se non ha funzionato

**«Nessun modo ha funzionato per questo sito»** vuol dire che ti serve il server di qualcuno. Prova queste soluzioni, una alla volta.

- **Tor.** È gratuito, riservato e lento. Ti serve Tor Browser, che trovi su [torproject.org](https://www.torproject.org/). Quel sito è bloccato? Manda la parola `windows` o `osx` a gettor@torproject.org: ti risponde il robot di Tor con i link. Poi torna nell’app, apri **Tor** nello stesso elenco e premi **Attiva**. Quando leggi che Tor è attivo, premi il grande pulsante **Connetti** in alto. Il tuo provider potrebbe accorgersi che usi Tor, ma non vede quali siti apri.
- **Chiave gratuita Cloudflare WARP.** È sotto **Altro**, in fondo alla pagina. Leggi le condizioni, metti la spunta, premi **Ottieni una chiave** e poi **Connetti**. Le reti che bloccano le VPN spesso bloccano anche questa.
- **Un amico o un familiare all’estero.** Può [condividere con te il suo internet](help-relatives.it.md).
- **[Un tuo server](own-server.it.md).** Costa, ma non lo usa nessun altro.
- **Server pubblici.** Sono l’ultima scelta, perché li gestiscono degli sconosciuti. Il proprietario vede quali siti apri. Quando li usi, non scrivere mai password e non aprire mai il sito della banca.

Se si aprono solo banche e servizi pubblici, leggi [Si aprono solo pochi siti consentiti](allowed-sites-only.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
