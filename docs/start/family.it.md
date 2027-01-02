---
layout: guide
lang: it
title: "Famiglia e amici"
description: "Un solo link del server per la famiglia, un nuovo indirizzo in un messaggio, limiti degli ospiti sul telefono e condivisione dei server trovati tra telefono e computer tramite il Wi-Fi di casa."
entrance: open
order: 15.5
---

# Famiglia e amici

[English](family.md)

Il pannello **Famiglia e amici** raccoglie gli strumenti per aiutare le persone di cui ti fidi. Sul computer apri **Internet**, scegli **Tutti i metodi e le impostazioni**, poi premi **Famiglia e amici**. Su Android apri **Altro** → **Aiuto** → **Famiglia e amici**.

Nulla passa dai server del progetto. I link contengono al loro interno i dati del server e vedi sempre cosa cambierà prima di aggiungere qualcosa.

## Aggiungi un link da una persona vicina

1. Incolla il link nel campo oppure premi **Apri il file con il link** per scegliere un file `.txt`.
2. Premi **Guarda cosa cambierà**. L’app verifica il link, salta i server già salvati e non modifica le impostazioni di protezione.
3. Controlla l’indirizzo e premi **Aggiungi al mio elenco**. La VPN non si connette né si attiva da sola.
4. Hai cambiato idea? Disconnetti la VPN se è attiva e premi **Annulla l’aggiunta** entro 10 minuti. Il server aggiunto viene rimosso da **I miei server**.

Su un telefono o un tablet Android l’ordine è lo stesso. Inquadra il codice o incolla il link, controlla cosa è stato trovato e premi **Aggiungi e connetti**. Per annullare, disconnetti la VPN, apri **Famiglia e amici** e premi **Annulla l’aggiunta**. Funziona per 10 minuti finché il sistema tiene aperta l’app. I server che hai aggiunto in seguito restano.

Su un telefono Android segui [la guida per Android](phone-android.it.md). Su un iPhone segui [la guida per iPhone](phone-iphone.it.md). Se non hai internet per scaricare l’app, vedi [come passare l’app senza internet](without-internet.it.md).

## Condividi un server o inviane uno sostitutivo

Apri **Condividi un server o inviane uno sostitutivo** dentro **Famiglia e amici**:

- Per un server personale che hai il permesso di condividere, sceglilo nell’elenco e premi **Crea un link e un codice QR**. Puoi usare **Copia link** o **Salva file**. Sono accettati solo server cifrati su protocolli supportati e con indirizzo pubblico.
- Per un unico server domestico condiviso con chiavi e limiti separati, premi prima **Condividi la mia connessione** (vedi [come condividere la tua connessione](help-relatives.it.md)). Torna in **Famiglia e amici**, scegli un ospite dall’elenco e guarda o modifica i suoi limiti con **Modifica i limiti di questo ospite**. Quando il tuo indirizzo di casa cambia, invia a tutti [un solo messaggio con il nuovo indirizzo](#sposta-tutti-su-un-nuovo-indirizzo-con-un-solo-messaggio). Non servono nuovi inviti.
- Limiti sbagliati? **Ripristina i limiti precedenti** funziona per 10 minuti e riporta anche la scadenza precedente. Il traffico dell’ospite resta conteggiato.

Il link, il codice QR e il file contengono la chiave. Inviali solo in privato.

## Sposta tutti su un nuovo indirizzo con un solo messaggio

L’indirizzo o la porta di casa possono cambiare e allora i vecchi inviti smettono di funzionare. Non serve distribuirne di nuovi.

1. Il proprietario apre **Condividi un server o inviane uno sostitutivo** e preme **Crea un messaggio con il nuovo indirizzo**. In quel momento la condivisione deve essere attiva.
2. L’app mostra quanti ospiti possono usare il messaggio e a quanti serve un nuovo invito. Puoi inviare il testo, il codice QR o il file in una chat di gruppo.
3. Ogni ospite incolla l’intero messaggio in **Famiglia e amici** e preme **Guarda cosa cambierà**. Su Android si può incollarlo o inquadrare il codice. L’app mostra il nuovo indirizzo.
4. Dopo aver premuto **Cambia l’indirizzo**, il server mantiene il suo posto nell’elenco, il nome, l’accesso e i limiti. Una VPN attiva passa al nuovo indirizzo. **Ripristina l’indirizzo precedente** funziona per 10 minuti.

Il messaggio è firmato con la chiave del server, quindi nessuno può inserirci un altro indirizzo. Non contiene chiavi. Solo gli ospiti che hanno ancora accesso possono leggere l’indirizzo. Chi è stato rimosso non può aprire un nuovo messaggio. Un vecchio messaggio non ripristina un vecchio indirizzo.

Serve comunque un nuovo invito se hai cambiato il sito di copertura o hai creato nuove chiavi. Invia un nuovo link agli ospiti che usano altre app, per esempio su un iPhone: solo Proxy Workbench e la nostra app Android capiscono questo messaggio. Se la tua casa ha un nome fisso invece di un indirizzo, non devi cambiare nulla.

## Mostra gli ospiti su telefono o tablet

1. Sul computer apri **Condividi un server o inviane uno sostitutivo** e premi **Mostra gli ospiti su telefono o tablet**.
2. Collega il telefono o il tablet alla stessa rete Wi-Fi di casa e inquadra il codice con la fotocamera. Va bene qualsiasi dispositivo con un browser, compresi iPhone e iPad. Il browser avvisa del certificato di questo computer: è normale.
3. La pagina mostra il nome, il traffico di oggi, la scadenza e i limiti di ogni ospite. Puoi modificare i limiti e ripristinare quelli precedenti.

La pagina si apre per un solo dispositivo e per 15 minuti. Non contiene chiavi, link né siti visitati. Per chiuderla prima, premi **Fine** sul telefono o **Disattiva** sul computer.

## Chiedi aiuto

1. Premi **Chiedi aiuto**. L’app crea un breve rapporto di stato solo con numeri e una categoria predefinita. Non contiene indirizzi, nomi né chiavi dei server.
2. Rileggi il testo e invialo tu usando **Copia il rapporto** o **Salva file**.
3. Quando chi ti aiuta ti manda un nuovo link o un file `.txt`, incollalo o aprilo nello stesso pannello, controlla le modifiche e conferma ogni volta.

## Condividi i server trovati tramite il Wi-Fi di casa

Due tuoi dispositivi sulla stessa rete Wi-Fi di casa possono passarsi i server pubblici che hanno funzionato oggi. Funziona tra due computer, tra un computer e un telefono Android o tra due telefoni. Apri **Famiglia e amici** e cerca **Condividi i server trovati tramite il Wi-Fi di casa**.

1. Entrambi i dispositivi devono consentire l’uso di server pubblici. I server personali non vengono mai inviati. Il trasferimento avviene direttamente tramite Wi-Fi, fuori dalla VPN, e non è disponibile se sono attive impostazioni di protezione rigorose.
2. Sul dispositivo che ha server pubblici funzionanti, premi **Condividi una volta**. L’accesso resta aperto per 5 minuti per un massimo di 8 server pubblici che hanno superato la verifica nelle ultime 24 ore.
3. Dai il codice all’altro dispositivo. Il telefono lo inquadra con la fotocamera. Per un computer, mandati il codice dal telefono in una chat qualsiasi e incollalo. Poi premi **Ricevi una volta e visualizza l’elenco**. Ogni codice funziona una sola volta e il trasferimento è cifrato.
4. Controlla l’anteprima e premi **Aggiungi al mio elenco** se vuoi tenere i server. Per interrompere prima, premi **Disattiva** sul computer o **Smetti di condividere** sul telefono Android.

Scopri cosa possono vedere i diversi proprietari dei server in [È sicuro?](is-it-safe.it.md).

## Se non ha funzionato

- **Il link è stato rifiutato.** Viene accettato solo un link completo e cifrato, lungo al massimo 2048 caratteri e con un indirizzo pubblico. Elenchi, proxy in chiaro e indirizzi locali vengono rifiutati.
- **La condivisione tramite Wi-Fi di casa non è disponibile.** Controlla che entrambi i dispositivi siano sulla stessa rete Wi-Fi di casa, consentano i server pubblici e non usino modalità di protezione rigorose.
- **Il codice di associazione non funziona più.** I codici scadono dopo 5 minuti o dopo un solo utilizzo. Chiudi la condivisione o premi **Disattiva**, poi premi di nuovo **Condividi una volta**.
- **Il messaggio con il nuovo indirizzo non corrisponde.** Incolla il messaggio intero. Se il tuo accesso è terminato o il proprietario ha cambiato le chiavi, chiedi un nuovo invito.
- **Non puoi annullare un’aggiunta.** Prima interrompi la VPN. L’annullamento non è possibile neanche se il server è stato poi disattivato, sostituito o selezionato.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
