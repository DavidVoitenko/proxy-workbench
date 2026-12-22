---
layout: guide
lang: it
title: "Scegli cosa passa dalla VPN"
description: "Tutto il computer o solo il browser, tutti i siti o solo alcuni."
entrance: open
order: 9
---

# Scegli cosa passa dalla VPN

[English](whole-computer.md)

All’inizio la VPN protegge il browser e la maggior parte dei programmi. Alcuni la ignorano e si collegano a internet come prima. Un interruttore fa passare tutti i programmi dalla VPN.

**L’interruttore che ti serve: Tutto il computer**

## Tutto il computer

1. Apri Proxy Workbench e a sinistra scegli **Internet aperto**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Connetti** e aspetta di vedere **Connesso**.
3. Attiva **Tutto il computer**.
4. Il sistema ti chiede il permesso. Su Mac o Linux inserisci la password; su Windows premi **Sì**. La finestra è del sistema e l’app non vede la password.
5. Aspetta che sotto l’interruttore compaia **Tutti i browser e le app**.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: L’interruttore Tutto il computer è attivo, sotto si legge Tutti i browser e le app -->

Disattiva l’interruttore per far passare di nuovo dalla VPN solo il browser e la maggior parte dei programmi. Non viene installato niente nel sistema, quindi dopo aver riavviato l’app dovrai dare il permesso un’altra volta.

## Solo alcuni siti

1. Premi **Tutti i modi e le impostazioni**, poi **Scegli quali siti passano dalla connessione**.
2. Scegli una delle tre opzioni:
   - **Tutti.**
   - **Solo i siti della mia lista.** Gli altri si aprono direttamente, come senza VPN.
   - **Tutti tranne.** Va bene per la banca e per altri siti che non accettano la VPN.
3. Scrivi i siti, uno per riga.
4. Premi **Salva**.

I siti che si aprono direttamente vedono sempre il tuo indirizzo.

## Non far passare niente fuori dalla VPN

Nella stessa pagina seleziona **Resta offline se la connessione si interrompe**. Se la VPN cade, i siti aspettano che torni. Per collegarti a internet senza VPN, premi **Disconnetti**.

## Se non ha funzionato

- **Hai chiuso la finestra del sistema.** Riattiva l’interruttore e dai il permesso.
- **Usi un computer del lavoro o della scuola.** Potrebbe non consentirtelo. Lascia spento l’interruttore: il browser funziona anche così.
- **È attiva un’altra VPN.** Spegnila prima.
- **Linux non mostra la richiesta della password.** Il desktop ha bisogno di `pkexec`. Installa il pacchetto `polkit` e riprova.
- **Un sito non si apre.** Aggiungilo a **Tutti tranne**.
