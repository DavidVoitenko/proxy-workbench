---
layout: guide
lang: it
title: "Apri i siti bloccati con un pulsante"
description: "Premi Connetti. L’app cerca un modo che funziona, gratis e senza registrazione."
entrance: open
order: 1
---

# Apri i siti bloccati con un pulsante

[English](connect.md)

È una VPN gratuita per il computer. Premi un pulsante e l’app cerca un modo che funzioni. Non servono un account né impostazioni.

**Il pulsante che ti serve: Connetti**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Connetti**. La prima volta l’app ti chiede dei server gratuiti: premi **Capito, connetti** oppure **Solo senza server altrui** per farne a meno.
3. Aspetta, di solito meno di un minuto.
4. Quando vedi **Sei connesso** oppure **Attivo, senza server**, apri il sito che prima non si apriva.
5. Hai finito? Premi **Disconnetti**.

![L’app è connessa: il grande pulsante rotondo, il paese e la velocità](../assets/screenshots/open/connected.webp)

**Da sapere.** I server gratuiti appartengono a sconosciuti, che possono vedere quali siti apri. Per navigare e guardare video vanno bene; per password e banca è meglio non usarli. Quando l’app usa un proxy gratuito o un modo senza server, anche il tuo provider internet vede quali siti apri.

## Se non ha funzionato

- **«Non ancora».** Internet funziona, ma questa rete ha bloccato tutti i modi trovati dall’app. Premi **Riprova**.
- **Non è servito.** Lascia l’app aperta e connettiti a un’altra rete Wi-Fi o all’hotspot di un telefono. Per mezz’ora l’app riprova da sola. Non succede nulla? Premi **Riprova**.
- **«Prima devi accedere o pagare per usare questa rete. Apri un sito qualsiasi nel browser e fallo: la ricerca riprenderà da sola»**. Apri un sito qualsiasi nel browser e fai quello che ti chiede. La ricerca continua da sola.
- **«Questa rete chiede prima di accedere o pagare.»** Apri un sito qualsiasi nel browser e fallo lì. La ricerca continua da sola.
- **Non funziona niente.** Riprova più tardi o con un’altra rete: i server gratuiti vanno e vengono. Se hai comprato un proxy, [collegati tramite quello](own-proxy.it.md).
- **Un sito continua a non aprirsi.** Premi **Tutti i metodi e le impostazioni**, poi **Capire perché un sito non si apre**, e [scrivi il suo indirizzo](site-does-not-open.it.md).
- **Un programma non passa dalla VPN.** Attiva [**Tutto il computer**](whole-computer.it.md).
- **La banca non funziona.** Premi **Disconnetti** mentre la usi oppure [falla passare fuori dalla VPN](whole-computer.it.md#solo-alcuni-siti).
- **Dopo un blocco non c’è più internet.** Riavvia l’app. [Scopri cosa fare](it-does-not-work.it.md#internet-è-sparito-del-tutto).

## Altre cose che puoi fare

- **Scegliere un paese.** Premi **Paese**. All’inizio è selezionato **Il più veloce**. Quando sei connesso, premi la scheda con il nome del paese.
- **Lasciare che l’app cambi server.** Se uno smette di funzionare, passa da sola al successivo. Se hai consentito i server gratuiti, può passare a quello di uno sconosciuto anche se avevi iniziato con il tuo proxy.
- **Chiudere la pagina.** La connessione resta attiva. Per disconnetterti, riapri Proxy Workbench. Su Mac puoi farlo anche dal menu accanto all’orologio.
- **Riavviare il computer.** Seleziona **Connetti all’avvio del computer** in **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione**: l’app si avvia e si riconnette. Se è attivo **Tutto il computer**, premi tu **Connetti**: il sistema chiede il permesso ogni volta.
- **Indicare i siti che devono aprirsi.** Premi **Tutti i metodi e le impostazioni**, poi **Impostare quali siti devono aprirsi** e **Quali siti devono aprirsi?**. Scrivine fino a otto e premi **Salva**. L’app si connette solo tramite un modo che li apre tutti.
- **Nascondere sempre il tuo indirizzo.** Alcuni modi aprono i siti senza un server, che così vedono il tuo indirizzo. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**, seleziona **Nascondi sempre il mio indirizzo** e premi **Salva**. L’app salta questi modi. Le chiamate nel browser e alcuni programmi possono comunque aggirare la VPN: attiva anche [**Tutto il computer**](whole-computer.it.md).


## Per chi se ne intende

- **Tor.** Installa Tor Browser da [torproject.org](https://www.torproject.org/). Premi **Tutti i metodi e le impostazioni**, poi **Per chi se ne intende** e **Tor**. Premi **Attiva**, torna alla prima pagina e premi **Connetti**. Tor è lento e il provider può vedere che lo usi, ma non quali siti apri.
- **Cloudflare WARP.** Premi **Tutti i metodi e le impostazioni**, poi **Per chi se ne intende** e **Cloudflare WARP**. Seleziona **Accetto le condizioni di Cloudflare** e premi **Ottieni una chiave**.
- **Altro.** [Collega il tuo server](i-have-a-key.it.md) o [condividi la tua connessione](help-relatives.it.md).

Non ha funzionato? Chiedi a un’IA o scrivi all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
