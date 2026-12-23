---
layout: guide
lang: it
title: "PlayStation: PS5 e PS4 tramite VPN"
description: "Inserisci l’indirizzo e la porta del telefono Android o del computer nelle impostazioni di rete della PlayStation."
entrance: open
order: 18.1
---

# PlayStation: PS5 e PS4 tramite VPN

[English](playstation.md)

Non puoi installare una VPN sulla PlayStation, ma nelle impostazioni di rete puoi configurare un proxy. Usa un telefono Android o un computer collegato alla stessa rete di casa.

**Il pulsante che ti serve: Condividi la VPN con una TV** (Android)

## Con un telefono Android

1. Connetti **Workbench VPN** sul telefono tramite un server. La modalità diretta senza server non può essere condivisa. Ecco [come installare l’app](phone-android.it.md).
2. Apri **Altro → Condividi la VPN con una TV** e premi **Condividi**. Sullo schermo appaiono un indirizzo e una porta. Lascia aperta questa pagina.
3. Collega la PlayStation allo stesso Wi-Fi, all’hotspot del telefono o al router di casa con un cavo LAN.
4. Apri le impostazioni del proxy sulla console:
   - Su PS5 vai in Impostazioni → Rete → Impostazioni → Configura connessione Internet, scegli la rete, premi il tasto Options sul controller, apri Impostazioni avanzate e cerca Server proxy.
   - Su PS4 vai in Impostazioni → Rete → Configura connessione Internet, scegli Wi-Fi o Cavo LAN, poi Personalizzata. Lascia IP, DHCP, DNS e MTU su Automatico o non specificati, finché non compare Server proxy.
   - Se dopo un aggiornamento del sistema una voce ha un nome diverso, apri le impostazioni della rete salvata e cerca Server proxy.
5. Scegli Usa e inserisci l’indirizzo e la porta mostrati sul telefono. La PlayStation non ha campi per nome utente o password del proxy.
6. Avvia Verifica connessione Internet. Sul telefono compare la domanda se il dispositivo è tuo: premi **Sì, consenti**. Ripeti la verifica Internet sulla PlayStation.

## Con un computer

1. Apri Proxy Workbench sul computer e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Telefono e altri dispositivi**, poi **TV e console**, **Console o TV con impostazione proxy** e **Mostra indirizzo e porta**.
3. Inserisci l’indirizzo e la porta sulla PS5 o PS4, nello stesso menu Server proxy.
4. Avvia la verifica Internet sulla PlayStation. Sul computer premi **Sì, consenti**, poi ripeti la verifica sulla console.

## Cosa passa e come tornare indietro

- PlayStation Store, le app video e i download dei giochi passano dalla VPN.
- Il gioco online usa soprattutto UDP e di solito aggira il proxy. Per questo serve un router con [un tuo server](i-have-a-key.it.md). Vedi [TV, console o router](tv-console-router.it.md).
- L’autorizzazione sul telefono dura solo per la sessione corrente. Se cade la VPN o il Wi-Fi, la condivisione si interrompe automaticamente.
- Se la condivisione si interrompe o il computer è spento, la PlayStation non ha internet. Nello stesso menu di rete imposta Server proxy su Non usare.

## Se non ha funzionato

- **Il telefono o il computer non chiede nulla.** La console deve essere sulla stessa rete di casa. La rete ospiti tiene separati i dispositivi. Se il computer chiede di consentire le connessioni in ingresso, accetta.
- **Funzionava, poi ha smesso.** Il router potrebbe aver assegnato un nuovo indirizzo al telefono o al computer, oppure la condivisione dal telefono si è interrotta. Controlla l’indirizzo e inseriscilo di nuovo.
- **Il negozio si apre, il gioco online no.** Il traffico dei giochi usa UDP e aggira il proxy. Per giocare online serve un router.

Qualcosa non funziona? Chiedi a un’IA o [scrivi al progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
