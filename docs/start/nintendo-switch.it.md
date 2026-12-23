---
layout: guide
lang: it
title: "Nintendo Switch e Switch 2 tramite VPN"
description: "Inserisci l’indirizzo e la porta del telefono Android o del computer nelle impostazioni di rete della Switch."
entrance: open
order: 18.2
---

# Nintendo Switch e Switch 2 tramite VPN

[English](nintendo-switch.md)

Non puoi installare una VPN su Nintendo Switch o Switch 2, ma nelle impostazioni di rete puoi configurare un proxy manuale. Usa un telefono Android o un computer collegato alla stessa rete.

**Il pulsante che ti serve: Condividi la VPN con una TV** (Android)

## Con un telefono Android

1. Connetti **Workbench VPN** sul telefono tramite un server. La modalità diretta senza server non può essere condivisa. Ecco [come installare l’app](phone-android.it.md).
2. Apri **Altro → Condividi la VPN con una TV** e premi **Condividi**. Sullo schermo appaiono un indirizzo e una porta.
3. Collega la Switch o Switch 2 allo stesso Wi-Fi, all’hotspot del telefono o allo stesso router con un cavo LAN.
4. Apri le impostazioni del proxy: Menu HOME → Impostazioni di sistema → Internet → Impostazioni Internet. Seleziona la rete salvata, scegli Modifica impostazioni e attiva Impostazioni proxy. Se una voce ha un nome leggermente diverso tra gli aggiornamenti di Switch e Switch 2, apri le impostazioni della rete salvata e cerca Proxy.
5. Inserisci l’indirizzo del telefono in Server e la porta in Porta. Lascia Autenticazione automatica su No. Seleziona Salva, poi **OK**.
6. Connettiti alla rete o avvia la verifica della connessione. Sul telefono compare la domanda se il dispositivo è tuo: premi **Sì, consenti**. Ripeti la verifica sulla console.

## Con un computer

1. Apri Proxy Workbench sul computer e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Telefono e altri dispositivi**, poi **TV e console**, **Console o TV con impostazione proxy** e **Mostra indirizzo e porta**.
3. Inserisci l’indirizzo e la porta sulla Switch o Switch 2, in Impostazioni proxy, e salva.
4. Avvia la verifica della connessione sulla console. Sul computer premi **Sì, consenti**, poi ripeti la verifica.

## Cosa passa e come tornare indietro

- Nintendo eShop, aggiornamenti, download e video passano dalla VPN.
- Il gioco online usa soprattutto UDP e di solito aggira il proxy. Per questo serve un router con [un tuo server](i-have-a-key.it.md). Vedi [TV, console o router](tv-console-router.it.md).
- L’autorizzazione sul telefono dura solo per la sessione corrente. Se cade la VPN o il Wi-Fi, la condivisione si interrompe automaticamente.
- Se la condivisione si interrompe o il computer è spento, la console non ha internet. Imposta di nuovo Impostazioni proxy su No e salva.

## Se non ha funzionato

- **Il telefono o il computer non chiede nulla.** La console deve essere sulla stessa rete di casa. La rete ospiti tiene separati i dispositivi. Se il computer chiede di consentire le connessioni in ingresso, accetta.
- **Funzionava, poi ha smesso.** Il router potrebbe aver assegnato un nuovo indirizzo al telefono o al computer, oppure la condivisione dal telefono si è interrotta. Controlla l’indirizzo e inseriscilo di nuovo.
- **eShop si apre, il gioco online no.** Il traffico dei giochi usa UDP e aggira il proxy. Per giocare online serve un router.

Qualcosa non funziona? Chiedi a un’IA o [scrivi al progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
