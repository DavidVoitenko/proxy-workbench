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

È una VPN gratuita per il computer. Premi un pulsante e l’app cerca un modo che funzioni. Non servono account né impostazioni.

**Il pulsante che ti serve: Connetti**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Connetti**. La prima volta l’app ti chiede se vuoi usare server gratuiti. Li gestiscono sconosciuti e vedono quali siti apri: vanno bene per navigare e guardare video, non per password e banca. Premi **Capito, connetti** oppure **Solo senza server altrui** per farne a meno.
3. Aspetta, di solito meno di un minuto.
4. Quando vedi **Sei connesso** oppure **Attivo, senza server**, apri il sito che prima non si apriva.
5. Hai finito? Premi **Disconnetti**.

![L’app è connessa: il grande pulsante rotondo, il paese e la velocità](../assets/screenshots/open/connected.it.webp)

> **Da sapere.** Quando l’app usa un proxy gratuito o un modo senza server, il tuo provider internet vede comunque quali siti apri.

## Se non ha funzionato

[Tre domande, un passo](it-does-not-work.it.md#tree)

- **«Non ancora».** Internet funziona, ma questa rete ha bloccato tutti i modi trovati dall’app. Premi **Riprova**.
- **Non è servito.** Lascia l’app aperta e connettiti a un’altra rete Wi-Fi o all’hotspot di un telefono. Per un’ora e mezza l’app rileva una nuova rete e cerca di nuovo da sola. Non succede nulla? Premi **Riprova**.
- **«Prima devi accedere o pagare per usare questa rete.»** Apri un sito qualsiasi nel browser e fallo lì. La ricerca continua da sola.
- **Non funziona niente.** Riprova più tardi o con un’altra rete: i server gratuiti vanno e vengono. Se hai comprato un proxy, [collegati tramite quello](own-proxy.it.md).
- **Un sito continua a non aprirsi.** Premi **Tutti i metodi e le impostazioni**, poi **Capire perché un sito non si apre**, e [scrivi il suo indirizzo](site-does-not-open.it.md).
- **Un programma non passa dalla VPN.** Attiva [**Tutto il computer**](whole-computer.it.md).
- **La banca non funziona.** Premi **Disconnetti** mentre la usi oppure [falla passare fuori dalla VPN](whole-computer.it.md#solo-alcuni-siti).
- **Dopo un blocco non c’è più internet.** Riavvia l’app. [Scopri cosa fare](it-does-not-work.it.md#internet-è-sparito-del-tutto).

## Altre cose che puoi fare

- **Scegliere un paese.** Premi **Paese**. All’inizio è selezionato **Il più veloce**. Quando sei connesso, premi la scheda con il nome del paese.
- **Vista semplice e passaggi successivi.** La prima schermata ricorda che entrambe le parti restano nel menu e che la pagina iniziale si può cambiare in fondo alla finestra. **Vista semplice** lascia un solo grande pulsante di connessione e gli avvisi di sicurezza. Le schermate vuote e i messaggi di errore mostrano un solo pulsante chiaro per sapere cosa fare dopo.
- **Lasciare che l’app cambi server.** Se uno smette di funzionare, passa da sola al successivo. Se non risponde nessuno dei tuoi server o proxy, ti chiede prima di usare il server di uno sconosciuto. Finché non rispondi, non si apre nessun sito.
- **Chiudere la pagina.** La connessione resta attiva. Per disconnetterti, riapri Proxy Workbench. Su Mac puoi farlo anche dal menu accanto all’orologio.
- **Riavviare il computer.** Seleziona **Connetti all’avvio del computer** in **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione**: l’app si avvia e si riconnette. Se è attivo **Tutto il computer**, premi tu **Connetti**: il sistema chiede il permesso ogni volta.
- **Indicare i siti che devono aprirsi.** Premi **Tutti i metodi e le impostazioni**, poi **Impostare quali siti devono aprirsi** e **Quali siti devono aprirsi?**. Scrivine fino a otto e premi **Salva**. L’app si connette solo tramite un modo che li apre tutti.
- **Nascondere sempre il tuo indirizzo.** <a id="always-hide"></a>Alcuni modi aprono un sito senza un server e in quel caso il sito vede il tuo indirizzo. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**, seleziona **Nascondi sempre il mio indirizzo** e premi **Salva**. L’app salta questi modi. Le chiamate nel browser e alcuni programmi possono comunque aggirare la VPN: attiva anche [**Tutto il computer**](whole-computer.it.md).

<a id="one-command"></a>

## Installazione con un solo comando

Chiudi prima Proxy Workbench. Per leggere lo script prima di eseguirlo, esegui solo la parte prima di `|`.

**macOS e Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 o successivo**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Lo script sceglie l’ultima versione per il tuo computer e ne verifica lo SHA-256 rispetto a GitHub. Questo non verifica l’autore della pubblicazione. Su Mac cerca in `~/Applications` e [leggi l’avviso del primo avvio](../program/download-warnings.md). Su Linux vengono aggiunti una voce nel menu e `~/.local/bin/proxy-workbench`. Su Windows viene eseguito il programma di installazione per il tuo account.

- **Anteprima:** sostituisci `| sh` con `| PW_DRY_RUN=1 sh`. In PowerShell esegui prima `$env:PW_DRY_RUN='1'`.
- **Scegliere una versione:** allo stesso modo usa `PW_VERSION` al posto di `PW_DRY_RUN` e un numero come `4.2.0` al posto di `1`.
- **Rimuovere l’app mantenendo i dati:** sostituisci `| sh` con `| sh -s -- --uninstall`. In una nuova finestra di PowerShell esegui `$env:PW_UNINSTALL='1'` e poi il comando Windows qui sopra. Chiudi quella finestra per azzerare l’impostazione. L’app ripristina prima le impostazioni di sistema. Se non ci riesce, resta installata e lo script spiega [cosa fare](remove-the-app.it.md).

Su Linux e macOS lo script avvia una volta la nuova app prima di confermare che è andato tutto a buon fine. Se il sistema non riesce ad avviarla, lo script indica il motivo e cosa può aiutare. Il comando continua a funzionare anche dopo che l’app si è [aggiornata da sola](../program/auto-update.md). Un file che non proviene da questo script né da una nostra versione resta al suo posto.

## Per chi se ne intende

- **Tor.** Premi **Tutti i metodi e le impostazioni**, poi **Per chi se ne intende** e **Tor**. Premi **Scarica Tor** se l’app te lo propone, poi **Attiva**. Torna alla prima pagina e premi **Connetti**. Tor è lento e il provider può vedere che lo usi, ma non quali siti apri.
- **Cloudflare WARP.** Un altro metodo gratuito, tramite la società Cloudflare. Premi **Tutti i metodi e le impostazioni**, poi **Per chi se ne intende** e **Cloudflare WARP**. Seleziona **Accetto le condizioni di Cloudflare** e premi **Ottieni una chiave**. Poi premi di nuovo **Connetti**.
- **Altro.** [Collega il tuo server](i-have-a-key.it.md) o [condividi la tua connessione](help-relatives.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
