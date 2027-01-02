---
layout: guide
lang: it
title: "Passa l’app senza internet"
description: "Passa l’app e i server su una chiavetta USB, via Bluetooth o sulla stessa rete Wi-Fi. Verifica un file firmato per quattro sistemi."
entrance: open
order: 15
---

# Passa l’app senza internet

[English](without-internet.md)

L’altra persona non riesce ad aprire la pagina di download. Puoi passarle tu l’app e i server funzionanti.

> **Qualcuno ti passa l’app?** Accettala solo da una persona che conosci. Un programma ricevuto da uno sconosciuto può fare qualsiasi cosa sul tuo dispositivo.

**Il pulsante che ti serve: Condividi l'app**

Per preparare con un clic un kit da viaggio con un paese scelto, i file di installazione, i profili per iPhone e un promemoria, vedi [Preparati prima di un viaggio](before-a-trip.it.md).

## Un file per quattro sistemi

Un file `.pwpack` contiene i file di installazione per Windows, Mac, Linux e Android e un elenco di server pubblici controllati dal progetto. Chiunque può copiarlo su chiavetta USB, via Bluetooth o su una rete locale. Puoi verificarlo anche senza internet. Per usare la VPN serve comunque una connessione internet attiva.

A partire dall’aggiornamento successivo alla 4.8.0, il progetto pubblica l’inizio firmato (`one/head`) e l’elenco dei server (`one/fresh.txt`) sul ramo `spare`. Chi può aprire GitHub può comporre il file `.pwpack` completo con `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` (oppure preparare un [kit da viaggio](before-a-trip.it.md)). Le versioni standard dalla 4.8.0 includono già la chiave pubblica dedicata agli aggiornamenti del progetto; `--public-key-file publisher.pub` serve solo per una chiave propria. Non usare mai una chiave o un programma di verifica forniti insieme a un file sconosciuto.

1. Copia il file sul computer. Questi comandi usano il nome `one.pwpack`. Controlla le firme, la scadenza e i checksum SHA-256 prima di passarlo ad altri.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Cerca `"ok": true`. Il campo `bytes` indica la dimensione totale. Controlla i nomi in `files` per scegliere il processore giusto. Per salvare i file di installazione in una nuova cartella chiamata `apps`, esegui

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Nulla si avvia da solo. [Apri in sicurezza il file corrispondente](../program/download-warnings.md#step-3-open-the-file). Per Android, copia l’APK giusto sul telefono.

3. Quando torna internet, puoi provare i server sul computer che riceve il file. Serve il componente di rete di Workbench.

   **I controlli avvengono fuori dalla VPN di Workbench.** I server pubblici possono vedere il tuo indirizzo. Esegui il comando solo se sei d’accordo:

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Solo i server che rispondono qui possono entrare nella riserva pubblica. Il comando si ferma se l’app sta usando il profilo o se le regole di protezione impediscono i controlli. Tieni attiva la protezione.

Il file scade tre giorni dopo la firma dell’elenco dei server da parte del progetto. Se la verifica fallisce, controlla l’orologio e chiedi un file più recente. Usa sempre lo stesso profilo di Workbench così ricorda le versioni e gli elenchi più recenti.

### Se prepari il file o GitHub non è disponibile

Chi pubblica mette nella stessa cartella i file di installazione di una versione, il suo `SHA256SUMS` e il file firmato `fresh.txt`. Nei sorgenti esegui `python packaging/offline_pack.py --help` per vedere le opzioni. Indica la versione e un checksum SHA-256 di `SHA256SUMS` verificato separatamente. Ometti `--output` per vedere la dimensione esatta prima della firma. Solo chi pubblica deve firmare; tutti gli altri possono passare lo stesso file.

I comandi facoltativi `fetch-list` e `fetch-update` richiedono `--allow-network` per scaricare fuori dalla VPN di Workbench. Per esempio, per salvare un nuovo elenco firmato nella cartella attuale, esegui

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

Con `--allow-backup`, il comando prova prima GitHub e poi eventuali indirizzi alternativi configurati dal progetto. Mantiene per un’ora il passaggio andato a buon fine. Puoi anche indicare un tuo indirizzo con `--mirror https://…` (questo attiva automaticamente `--allow-backup`). Ometti l’opzione per usare solo GitHub. Se non è configurato alcun indirizzo alternativo, è disponibile solo GitHub. Una firma non valida ferma il download. Per Windows e Mac, `python -m proxy_workbench.delivery.offline_pack fetch-update --help` elenca le opzioni per salvare un aggiornamento firmato. Servono la versione e un checksum SHA-256 di `updates.json` verificato separatamente.

### Sedi di download alternative su desktop e Android

Senza alcuna impostazione l’app legge gli elenchi dei server da GitHub e, se non risponde, dalle copie su jsDelivr e altri siti. Per impostazione predefinita gli aggiornamenti arrivano solo da GitHub. Le posizioni di riserva aggiungono `raw.githubusercontent.com`, `cdn.jsdelivr.net` e il tuo indirizzo HTTPS per gli aggiornamenti, e `proxyworkbench.com` e il tuo indirizzo per gli elenchi dei server.

A partire dall’aggiornamento successivo alla 4.8.0, quando GitHub non risponde l’app cerca una nuova versione anche lì. Ogni posizione ospita una breve nota firmata con la chiave dedicata agli aggiornamenti del progetto (separata dalla chiave degli elenchi server). Indica la versione più recente, la somma di ogni file e di ogni parte e le versioni ritirate. L’app crede solo a questa nota e non propone mai una versione vecchia o ritirata. Se anche questi siti sono bloccati, chiedi il file a chi può aprire GitHub, oppure passalo [via Wi-Fi](#siete-nella-stessa-stanza-via-wi-fi) o [su chiavetta USB](#la-porti-su-una-chiavetta-usb).

- **Su computer:** apri **Come funziona → Aggiornamenti → Posizioni di download di riserva**, attiva l’interruttore e inserisci eventualmente il tuo indirizzo HTTPS. I nostri elenchi da un altro indirizzo sono accettati solo con la nostra firma. Un aggiornamento è accettato solo con la firma del progetto e la somma SHA-256 corretta. I file grandi arrivano in parti verificate e un download interrotto riprende dalla parte successiva. **Diagnostica** mostra da dove provengono l’ultimo elenco e l’ultimo aggiornamento (il tuo indirizzo non viene mai scritto in un pacchetto diagnostico).
- **Su Android:** apri **Altro → Per chi se ne intende → Aggiornamento → Maggiori dettagli → Siti di download alternativi**. L’app si rivolge alle sedi del progetto solo quando GitHub non risponde o quando GitHub indica una nuova versione senza fornire il file. Interroga invece il tuo indirizzo personale a ogni controllo. La sede contattata vede il tuo indirizzo IP. Un file viene accettato solo con la firma della nostra app. L’origine degli ultimi elenchi di server e aggiornamenti compare in **Va tutto bene?** e nel suo rapporto in testo semplice (senza il tuo indirizzo personale).

## Siete nella stessa stanza: via Wi-Fi

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Condividi l'app**. Apri **GitHub non si apre?** e premi **Passala senza internet**.
3. In **Aggiungi l’app per**, scegli il sistema dell’altro dispositivo.
4. Premi **Condividi via Wi-Fi**. Vedrai un codice QR e un numero.
5. L’altra persona si collega alla stessa rete Wi-Fi, inquadra il codice QR con la fotocamera e apre la pagina. Il browser potrebbe avvisare che il certificato della pagina non è valido: è normale, la pagina è sul tuo computer. Poi inserisce il numero.
6. Da quella pagina scarica l’app e la apre.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Codice e numero da usare sull’altro dispositivo" width="440">

Con un telefono Android è più semplice: tocca **Altro**, poi **Condividi l’app**, **GitHub non si apre?** e **Condividi via Wi-Fi**. Il Wi-Fi non deve essere collegato a internet: basta l’hotspot di un telefono.

## La porti su una chiavetta USB

1. Scarica l’app per l’altro computer dalla [pagina dei download](https://proxyworkbench.com/download.it.html). [Confronta il checksum](../program/download-warnings.md#step-2-compare-the-checksum) e copia il file sulla chiavetta.
2. Apri Proxy Workbench, scegli **Internet**, poi **Tutti i metodi e le impostazioni** e **Condividi l'app**. Apri **GitHub non si apre?**, premi **Passala senza internet** e scegli i server in **Quali server dare**.
3. Premi **Crea un file**. Vedrai un file il cui nome finisce in `.pwopen` e una password.
4. Copia il file sulla chiavetta. Scrivi la password su un foglio e conservala separatamente.
5. Sull’altro computer, copia entrambi i file dalla chiavetta e [apri l’app in sicurezza](../program/download-warnings.md#step-3-open-the-file).
6. Nell’app sull’altro computer, apri lo stesso percorso: **Condividi l'app → GitHub non si apre? → Passala senza internet**. Premi **Ho ricevuto un file**, scegli il file che finisce in `.pwopen` e inserisci la password.
7. Premi **Verifica il file**, poi **Aggiungi i server e salva i file**. Infine premi **Connetti**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: File salvato e password mostrata dall’app -->

**Da sapere.** Chi riceve i tuoi server li usa come fai tu. Passali solo a persone fidate.

## Se non ha funzionato

- **Non trovi il file salvato.** Premi **Copia** accanto al percorso. Su Mac, nel Finder premi Cmd+Shift+G e incolla il percorso. Su Windows, incollalo nella barra degli indirizzi di una cartella, cancella il nome del file in fondo e premi Invio.
- **L’altro computer segnala che manca una parte dell’app.** Probabilmente l’ha rimossa un antivirus: [ecco cosa fare](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Oppure premi **Prendilo da un file** e scegli il file `.pwopen`, se avevi incluso l’app per quel sistema.
- **La password non viene accettata.** Confrontala con quella sul foglio, un gruppo alla volta. Non contiene mai le lettere I, L, O o U.
- **Il browser avvisa che il certificato della pagina non è valido.** È normale: la pagina è sul tuo computer. Controlla il numero.
- **L’altra persona ha un iPhone.** Vedi [Connetti un iPhone](phone-iphone.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
