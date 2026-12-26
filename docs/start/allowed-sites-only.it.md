---
layout: guide
lang: it
title: "Si aprono solo i siti consentiti"
description: "Scopri se la tua rete lascia passare solo alcuni siti e cosa puoi ancora provare."
entrance: both
order: 3
---

# Si aprono solo i siti consentiti

[English](allowed-sites-only.md)

Alcune reti aprono solo i siti presenti in un elenco approvato, per esempio banche, siti pubblici e alcune grandi aziende del paese. Tutto il resto non risponde, e nemmeno i server normali. Succede soprattutto con le reti mobili.

**Nessuno può garantire una via d’uscita da una rete così, nemmeno questa app.** Dipende dall’operatore e dalla zona e può cambiare nel giro di un giorno.

Quando per te restano aperti solo pochi siti, nessuno riesce a uscire.

**Il pulsante che ti serve: Verifica se qui si aprono solo i siti consentiti**

## Su un telefono Android

La nostra app [Workbench VPN](phone-android.it.md) controlla la rete del telefono. Non ti serve un computer.

1. Spegni il Wi-Fi e qualsiasi altra VPN: ora il telefono usa la rete mobile.
2. Apri l’app e tocca **Altro**, poi **Reti chiuse**.
3. Tocca **Verifica**.
4. Leggi la risposta. Resta visibile anche nella pagina principale.
   - **«Rete normale».** Tocca **Home** e **Connetti**: basta il pulsante.
   - **«Qui si aprono solo i siti autorizzati».** Continua con il passo 5.
   - **Nessuna risposta chiara.** Fai una prova: se si apre la banca ma non `wikipedia.org` e `github.com`, continua con il passo 5.
5. Collegati a un’altra rete, per esempio al Wi-Fi di casa, e tocca **Connetti**.
6. Non hai un’altra rete? Tocca **Connetti** qui. L’app prova i server che ha salvato in anticipo.

**Prepara in anticipo.** La stessa pagina mostra quanti server ci sono nella riserva e quando è stata aggiornata. Il pulsante **Prepara** la raccoglie subito: fallo con una rete normale. L’app la aggiorna anche da sola: consenti una volta i server gratuiti con **Ho capito, connetti** e apri ogni tanto l’app mentre sei connesso al Wi-Fi. Una volta al giorno aggiorna una riserva di fino a 100 server attivi, se ci sono elenchi per una rete del genere.

## Su un computer

1. Sul telefono spegni il Wi-Fi e qualsiasi VPN, poi attiva l’hotspot (su iPhone, **Hotspot personale**). Collega il computer: ora usa la rete mobile.
2. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Premi **Tutti i metodi e le impostazioni**, poi **Capire perché un sito non si apre**.
4. Premi **Verifica se qui si aprono solo i siti consentiti** e leggi la risposta.
   - **«Questa rete non ha un elenco di siti consentiti».** Basta [un pulsante](connect.it.md).
   - **«Su questa rete ora si aprono solo i siti dell’elenco consentito».** Continua con il passo 5.
   - **Nessuna risposta chiara.** Per ora l’app conosce i siti approvati di tre paesi. Altrove, fai una prova: se si apre la banca ma non `wikipedia.org` e `github.com`, continua con il passo 5.
5. Collegati a un’altra rete, per esempio al Wi-Fi di casa, e premi **Connetti**. Spesso la rete di casa non ha un elenco del genere.
6. Non hai un’altra rete? Premi **Connetti** qui. L’app prova i server che ha salvato in anticipo.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Risultato della verifica dell’elenco di siti consentiti" width="440">

Hai un iPhone e non hai un computer? Se sul telefono si apre il sito della tua banca, ma `wikipedia.org` e `github.com` no, probabilmente c’è un elenco di siti consentiti.

## Preparati mentre internet funziona ancora

Su una rete del genere non puoi più scaricare niente, quindi l’app sul computer salva i server in anticipo.

1. Premi una volta **Connetti** e consenti l’uso dei server gratuiti con **Capito, connetti**.
2. Avvia l’app ogni tanto. Una volta al giorno aggiorna una riserva di fino a 200 server attivi e la salva sul computer.
3. Condividi la riserva anche con una persona vicina: [passale l’app senza internet](without-internet.it.md).

Finché la rete funziona, nessuno può sapere quali server riusciranno a passare quando sarà bloccata. A volte ne passa qualcuno, a volte nessuno.

## Ultima possibilità: un tuo server d’ingresso

Noleggi due server: uno all’estero e uno nel tuo paese. Ha un costo, e paghi anche per ogni indirizzo che non passa. L’azienda di hosting nel tuo paese sa chi ha noleggiato il server e potrebbe doverlo comunicare alle autorità. Le regole cambiano da un paese all’altro: informati prima. [Come funziona](own-entry-server.it.md)

## Se non ha funzionato

- **La verifica non dà una risposta chiara.** Per ora è normale nella maggior parte dei paesi: fai una prova come descritto sopra. Altrimenti aspetta qualche minuto e riprova; le restrizioni possono comparire e sparire.
- **Ieri funzionava.** L’elenco cambia. Riprova con l’altra rete.
- **Devi solo chiamare o scrivere.** Per le normali telefonate e gli SMS non serve internet.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
