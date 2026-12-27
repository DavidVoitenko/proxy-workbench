---
layout: guide
lang: it
title: "Connetti un iPhone: tre modi"
description: "Con server gratuiti dal computer, senza app sulla stessa rete Wi-Fi o con un proxy personale."
entrance: open
order: 3
---

# Connetti un iPhone: tre modi

[English](phone-iphone.md)

**Telefono e altri dispositivi → iPhone e Apple TV → VPN con cambio automatico del server**

Installa l’app gratuita sing-box su iPhone o iPad. Scegli «Nuovo profilo» → «Scansiona codice QR». Salva il profilo e autorizza la connessione VPN. Funziona senza questo computer. L’elenco si aggiorna automaticamente. I gestori dei server pubblici possono vedere quali siti visiti.

[sing-box · Profilo con opzioni](iphone-auto-switch.it.md) · [Senza app né App Store](iphone-built-in-vpn.it.md) · [Aggiungi Proxy Workbench alla schermata Home](iphone-home-screen.it.md)

Non hai un computer? [Configura una VPN gratuita su iPhone senza computer](iphone-without-computer.it.md). Non sai quale metodo fa per te? [Rispondi a tre brevi domande](iphone.it.md).

**Prima, sul computer:** apri Proxy Workbench, scegli **Internet**, premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router** e **iPhone e Apple TV**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Cosa serve | Funziona fuori casa |
| --- | --- | --- |
| [1. Con server gratuiti](#1-con-server-gratuiti) | Niente di tuo | Sì, finché i server disponibili funzionano |
| [2. Senza app, con questa rete Wi-Fi](#2-senza-app-con-questa-rete-wi-fi) | Un computer sempre acceso | No |
| [3. Con il mio proxy](#3-con-il-mio-proxy) | Un proxy che hai comprato | Sì |

## 1. Con server gratuiti

1. Sul computer scegli **Con server gratuiti** e premi **Trova server e mostra il codice**. Il computer cerca e controlla i server gratuiti, poi mostra un codice.
2. Inquadra il codice con la fotocamera dell’iPhone e apri la pagina. Safari avvisa che la connessione non è privata. È normale: la pagina è sul tuo computer. Tocca **Mostra dettagli**, poi **visita questo sito web**.
3. La pagina compila i campi da sola. Se ti chiede un codice, inserisci quello mostrato dal computer e tocca **Ricevi**.
4. Tocca **Installa** accanto al nome dell’app e scaricala dall’App Store.
5. Torna alla pagina e tocca **Aggiungi a** accanto allo stesso nome.
6. Nell’app attiva la connessione. L’iPhone ti chiede di configurare la VPN: tocca **Consenti**.
7. Apri il sito che prima non si apriva.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Il computer mostra un codice per l’iPhone" width="440">

L’elenco sul telefono si aggiorna da solo mentre il computer è acceso e i due dispositivi sono sulla stessa rete Wi-Fi. Fuori casa resta l’ultimo elenco e i server gratuiti smettono presto di funzionare.

Questi server sono gestiti da sconosciuti, che vedono quali siti apri. Non inserire password e non aprire la banca tramite loro.

## 2. Senza app, con questa rete Wi-Fi

**Wi-Fi di casa**

Per iPhone e iPad su questa rete. Lascia il computer acceso e connesso tramite un server per tutti i siti. Il profilo configura il Wi-Fi e il proxy. La password resta nel profilo sul dispositivo. Senza questo computer, le pagine in Safari restano in attesa o mostrano un errore. Le app che ignorano il proxy possono connettersi direttamente. La condivisione resta attiva finché non la disattivi.

**Mostra codice QR** · Un solo download sulla rete di casa entro 5 minuti. Non mostrare il codice ad altri. Apri il link del codice in Safari sulla stessa rete. Se compare un avviso, confronta l’indirizzo e l’impronta del certificato. Consenti il download. Entro 8 minuti vai su Impostazioni → Profilo scaricato → Installa.

**Smetti di condividere con tutti i dispositivi** · Condivisione disattivata. Rimuovi il profilo Wi-Fi nelle impostazioni del dispositivo per ripristinare l’accesso precedente.

### Altri metodi con questo computer

1. Sul computer premi **Connetti** e aspetta di vedere **Sei connesso**.
2. Scegli **Senza app, con questo Wi-Fi**. Vedrai un codice.
3. Scansionalo con l’iPhone e tocca **Copia l’indirizzo** nella pagina.
4. Sull’iPhone apri **Impostazioni → Wi-Fi** e tocca la «i» accanto alla tua rete.
5. In fondo, apri **Configura proxy**, scegli **Automatico**, incolla l’indirizzo in **URL** e tocca **Salva**.
6. Torna alla pagina e tocca **Controlla**.

Funziona con Safari e la maggior parte delle app. Chiamate, giochi, posta e alcune app di messaggistica passano fuori dal computer. Telegram ha un pulsante apposito nella stessa pagina. Funziona finché non disattivi la condivisione sul computer, su un massimo di otto dispositivi alla volta: per il telefono successivo, premi **Un altro telefono**. Se il computer è spento o resta senza connessione per circa un minuto e mezzo, l’iPhone non te lo segnala: si collega direttamente a internet e i siti vedono il tuo vero indirizzo. Quando la connessione torna, lo stesso indirizzo funziona di nuovo. Ti servono un nuovo codice e un nuovo indirizzo solo se il router ne ha assegnato un altro al computer.

**Quando hai finito,** scegli **Spento** nella stessa schermata. Altrimenti, quando il computer è spento, i siti si aprono lentamente, non si aprono affatto oppure si aprono direttamente e vedono il tuo vero indirizzo.

## 3. Con il mio proxy

1. Sul computer [aggiungi il proxy](own-proxy.it.md) e connettiti.
2. Premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router**, **iPhone e Apple TV** e **Con il mio server**. Vedrai un codice.
3. Sull’iPhone segui i passaggi dal 2 al 7 del primo metodo.

Da quel momento il telefono funziona senza il computer. Il codice dà accesso al tuo proxy: non mostrarlo a sconosciuti. Anche un link del [tuo server](i-have-a-key.it.md) si trasferisce al telefono allo stesso modo.

## Se non ha funzionato

- **La pagina non si apre sul telefono.** Controlla che sia sulla stessa rete Wi-Fi. Spesso una rete per gli ospiti separa i dispositivi.
- **Nell’App Store non trovi l’app.** La selezione dipende dal paese del tuo account. Sul computer premi **Scegli un’altra app**.
- **L’app chiede subito di pagare.** Confronta il nome dello sviluppatore con quello sulla pagina: esistono app simili. Anche alcune app affidabili sono a pagamento, quindi puoi sceglierne un’altra.
- **Il telefono è connesso, ma i siti non si aprono.** Mostra di nuovo il codice e trasferisci un elenco aggiornato, oppure prova il secondo metodo.
- **Il tuo proxy non è compatibile.** Il computer te lo dice e spiega il motivo. Premi **Scegli un’altra app**.
- **Non hai un computer.** Segui la [guida per configurare una VPN gratuita senza computer](iphone-without-computer.it.md). Per il terzo metodo con il tuo proxy basta una sola volta il computer di qualcuno vicino a te.

Queste app sono create da altre persone e il progetto non può controllarle.

Vedi anche: [DNS cifrato in un solo file e proxy Wi-Fi](iphone-dns-proxy.it.md) · [cinque app gratuite senza computer](iphone-apps.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
