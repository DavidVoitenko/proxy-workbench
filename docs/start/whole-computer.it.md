---
layout: guide
lang: it
title: "Scegli cosa passa dalla VPN"
description: "Tutto il computer o solo il browser, tutti i siti o solo alcuni."
entrance: open
order: 8
---

# Scegli cosa passa dalla VPN

[English](whole-computer.md)

All’inizio la VPN protegge il browser e la maggior parte dei programmi. Alcuni la ignorano e si collegano a internet come prima. Un interruttore fa passare tutti i programmi dalla VPN.

**L’interruttore che ti serve: Tutto il computer**

## Tutto il computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Connetti** e aspetta di vedere **Sei connesso**.
3. Premi **Tutti i metodi e le impostazioni** e attiva **Tutto il computer**. Vedi **Attivo, senza server** e non trovi l’interruttore? L’app ora funziona senza server. Premi **Connetti attraverso un server**, poi attiva **Tutto il computer**. Per passare sempre da un server, scegli **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione**, seleziona **Nascondi sempre il mio indirizzo**, premi **Salva** e connettiti di nuovo.
4. Il sistema ti chiede il permesso. Su Mac o Linux inserisci la password; su Windows premi **Sì**. Se il tuo account Windows non ha i diritti di amministratore, Windows chiede la password a un amministratore di questo computer. Senza questa password, la VPN funziona comunque per il browser. La finestra è del sistema e l’app non vede la password.
5. Aspetta che sotto l’interruttore compaia **Tutti i browser e le app**.

![L’interruttore Tutto il computer è attivo, sotto si legge Tutti i browser e le app](../assets/screenshots/open/whole-computer.it.webp)

Quando l’interruttore è attivo, l’app usa solo metodi tramite server. Disattivalo per far passare di nuovo dalla VPN solo il browser e la maggior parte dei programmi. Non viene installato niente nel sistema, quindi dopo aver riavviato l’app dovrai dare il permesso un’altra volta.

## Solo alcuni siti

1. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**.
2. Scegli una delle tre opzioni:
   - **Tutti.**
   - **Solo i siti del mio elenco.** Gli altri si aprono direttamente, come senza VPN.
   - **Tutti tranne.** Va bene per la banca e per altri siti che non accettano la VPN.
3. Scrivi i siti, uno per riga.
4. Premi **Salva**.

I siti che si aprono direttamente vedono sempre il tuo indirizzo.

Sotto **Regole pronte per i siti**, scegli i set che ti servono, controlla quali siti passano direttamente e salva. I siti fuori dalla VPN vedono il tuo indirizzo IP. Accetta solo se è quello che vuoi. Le tue regole hanno la priorità. Deseleziona i set e salva per mantenere solo le tue regole.

## Solo alcuni programmi

Su Windows e Linux puoi scegliere come funziona l’elenco dei programmi:

1. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**.
2. Sotto **Programmi**, scegli una delle due opzioni:
   - **Questi programmi senza VPN.** Si collegano direttamente mentre tutto il resto passa dalla VPN.
   - **Solo questi programmi via VPN.** Tutto il resto si collega direttamente, incluso il DNS.
3. Aggiungi i programmi con **Scegli un programma**. Se un programma ne avvia un altro, come un launcher di giochi o un programma di supporto, aggiungi anche quel file.
4. Per **Solo questi programmi via VPN**, attiva anche **Tutto il computer, tutti i programmi (VPN)** e premi **Salva**. Un proxy di sistema non sa distinguere i programmi.

Quando **Solo questi programmi via VPN** è attivo e nessun server risponde, perdono la connessione solo i programmi nell’elenco. Lascia selezionato **Resta offline se la connessione cade**: così non escono direttamente nemmeno mentre la VPN si riavvia. In questa modalità, anche un browser impostato manualmente sulla porta locale dell’app passa dalla VPN. Se l’elenco è vuoto, il pulsante **Connetti** resta disattivato finché non aggiungi un programma.

Su macOS il sistema non comunica in modo affidabile quale programma abbia aperto una connessione, quindi questa scelta è nascosta. Usa invece gli elenchi di siti qui sopra.

Da riga di comando passa `--device` e uno o più percorsi `--only-app`:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Se la VPN si interrompe

Per evitare che i siti vedano il tuo vero indirizzo quando la VPN si interrompe, apri **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione**, seleziona **Resta offline se la connessione cade** e premi **Salva**. I siti nel browser aspetteranno che la VPN torni. I programmi che la ignorano continueranno a collegarsi direttamente: per proteggerli, attiva anche **Tutto il computer**. Uscire dall’app o premere **Disconnetti** interrompe questa protezione.

## Se non ha funzionato

- **Hai chiuso la finestra del sistema.** Riattiva l’interruttore e dai il permesso.
- **Usi un computer del lavoro o della scuola.** Potrebbe non consentirtelo. Lascia spento l’interruttore: il browser funziona anche così.
- **È attiva un’altra VPN.** Prima disattiva l’altra.
- **Linux non mostra l’interruttore.** Il desktop ha bisogno di `pkexec`. Installa il pacchetto `polkit` (su alcuni sistemi `pkexec`) e riavvia l’app.
- **Un sito non si apre.** Aggiungilo a **Tutti tranne**.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
