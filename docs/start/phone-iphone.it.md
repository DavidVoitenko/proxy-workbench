---
layout: guide
lang: it
title: "Connetti un iPhone: tre modi"
description: "Con il tuo server, con server gratuiti dal computer o senza app usando la stessa rete Wi-Fi."
entrance: open
order: 3
---

# Connetti un iPhone: tre modi

[English](phone-iphone.md)

Non abbiamo un’app per iPhone. Il computer prepara tutto e l’iPhone scansiona un codice. Devono essere collegati alla stessa rete Wi-Fi.

**Prima, sul computer:** apri Proxy Workbench, scegli **Internet aperto**, premi **Connetti un telefono**, poi **iPhone**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download).

| | Cosa serve | Funziona fuori casa |
| --- | --- | --- |
| [1. Con il mio server](#1-con-il-mio-server) | Un link di un servizio VPN, di un amico o del tuo server | Sì |
| [2. Senza il mio server](#2-senza-il-mio-server) | Niente | Sì, finché i server nell’elenco restano attivi |
| [3. Senza app](#3-senza-app-con-questa-rete-wi-fi) | Un computer sempre acceso | No |

## 1. Con il mio server

1. Sul computer [aggiungi il link](i-have-a-key.it.md), poi scegli **Con il mio server**. Vedrai un codice.
2. Inquadra il codice con la fotocamera dell’iPhone e apri la pagina.
3. Scrivi il numero mostrato sul computer e tocca **Ricevi**.
4. Tocca **Installa** e scarica l’app dall’App Store.
5. Torna alla pagina e tocca **Aggiungi a** accanto al nome dell’app.
6. Nell’app attiva la connessione. L’iPhone ti chiede di configurare la VPN: tocca **Consenti**.
7. Apri il sito che prima non si apriva.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Il computer mostra un codice per l’iPhone e un numero da inserire" width="440">

Da quel momento il telefono funziona senza il computer. Il codice apre il tuo server, quindi non mostrarlo a sconosciuti.

## 2. Senza il mio server

1. Sul computer scegli **Senza il mio server**.
2. Premi **Trova server e mostra il codice**. Il computer cerca e controlla server gratuiti.
3. Sull’iPhone segui i passaggi da 2 a 7 del primo modo.

L’elenco sul telefono si aggiorna da solo mentre il computer è acceso e i due dispositivi sono sulla stessa rete Wi-Fi. Fuori casa resta l’ultimo elenco e i server gratuiti smettono presto di funzionare.

Questi server sono gestiti da sconosciuti, che vedono quali siti apri. Non inserire password e non aprire la banca tramite loro.

## 3. Senza app, con questa rete Wi-Fi

1. Sul computer premi **Connetti** e aspetta di vedere **Connesso**.
2. Scegli **Senza app, con questa rete Wi-Fi**. Vedrai un codice.
3. Scansionalo con l’iPhone e tocca **Copia l’indirizzo** nella pagina.
4. Sull’iPhone apri **Impostazioni → Wi-Fi** e tocca la «i» accanto alla tua rete.
5. In fondo, apri **Configura proxy**, scegli **Automatico**, incolla l’indirizzo in **URL** e tocca **Salva**.
6. Torna alla pagina e tocca **Controlla**.

Funziona con Safari e la maggior parte delle app. Chiamate, giochi, posta e alcune app di messaggistica passano fuori dal computer. Telegram ha un pulsante apposito nella stessa pagina. Il codice vale per un solo telefono e scade dopo due ore.

**Quando hai finito,** scegli **Disattivato** nella stessa schermata. Altrimenti, quando il computer è spento, i siti saranno molto lenti o non si apriranno.

## Se non ha funzionato

- **La pagina non si apre sul telefono.** Controlla che sia sulla stessa rete Wi-Fi. Spesso una rete per gli ospiti separa i dispositivi.
- **Nell’App Store del tuo paese non trovi l’app.** Sul computer premi **Scegli un’altra app**.
- **L’app chiede subito di pagare.** Confronta il nome dello sviluppatore con quello sulla pagina: esistono app simili. Anche alcune app affidabili sono a pagamento, quindi puoi sceglierne un’altra.
- **Il telefono è connesso, ma i siti non si aprono.** Mostra di nuovo il codice e trasferisci un elenco aggiornato, oppure prova il terzo modo.
- **Il tuo server non è compatibile.** Il computer te lo dice e spiega il motivo. Scegli un’altra app o un altro server.
- **Non hai un computer.** Installa una di queste app e incolla il link del tuo servizio VPN: Happ, Streisand, Karing, Hiddify o Shadowrocket.

Queste app sono create da altre persone e il progetto non può controllarle. Abbiamo provato tutti e tre i modi senza un iPhone vero.
