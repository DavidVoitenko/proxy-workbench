---
layout: guide
lang: it
title: "PlayStation: PS5 e PS4 tramite VPN"
description: "Inserisci l’indirizzo e la porta del telefono Android o del computer nelle impostazioni di rete della PlayStation."
entrance: open
order: 17
---

# PlayStation: PS5 e PS4 tramite VPN

[English](playstation.md)

Non puoi installare un’app VPN sulla PlayStation, ma nelle impostazioni di rete puoi configurare un proxy ([guida Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation non supporta reti solo IPv6.

**Cosa ti serve:** una PS5 o una PS4 e un telefono Android o un computer collegato alla stessa rete Wi-Fi di casa o all’hotspot del telefono (oppure allo stesso router tramite cavo). Una rete Wi-Fi ospiti tiene separati i dispositivi e non funziona.

**Il pulsante che ti serve: Condividi la VPN** (Android)

## Con un telefono Android

1. Connetti **Workbench VPN** sul telefono tramite un server. La modalità diretta senza server non può essere condivisa. Ecco [come installare l’app](phone-android.it.md).
2. Apri **Altro → Condividi la VPN** e tocca **Condividi**. Lascia aperta questa pagina: **Indirizzo** e **Porta** si trovano subito sotto i passaggi (di solito la porta è `8899`).
3. Collega la PlayStation allo stesso Wi-Fi, all’hotspot del telefono oppure allo stesso router di casa con un cavo LAN.
4. Apri le impostazioni del proxy sulla console:
   - Su PS5 vai in Impostazioni → Rete → Impostazioni → Configura connessione Internet. Evidenzia la rete Wi-Fi o LAN, premi il tasto Opzioni sul controller DualSense, scegli Impostazioni avanzate e apri Server proxy.
   - Su PS4 vai in Impostazioni → Rete → Configura connessione Internet, scegli Usa Wi-Fi o Usa un cavo LAN, poi Personalizzata. Lascia Impostazioni indirizzo IP su Automatico, Nome host DHCP su Non specificare, Impostazioni DNS su Automatico e Impostazioni MTU su Automatico finché non compare Server proxy.
5. Imposta Server proxy su Usa e compila esattamente i campi: Indirizzo (da **Indirizzo** sul telefono o computer) e Numero di porta (da **Porta**). Non ci sono campi per nome utente o password. Seleziona Fatto.
6. Avvia Verifica connessione Internet sulla console. Sul telefono compare la domanda se il dispositivo è tuo: tocca **Sì**. Avvia di nuovo Verifica connessione Internet.

**Come verificare che funzioni:** il test di connessione sulla PlayStation riesce, l’indirizzo della console compare in **Dispositivi autorizzati** sul telefono e lo store o il video si apre nel paese della VPN.

## Con un computer

1. Apri Proxy Workbench sul computer e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router**, poi **TV e console**, **Console o TV con impostazione proxy** e **Mostra indirizzo e porta**. Su quella pagina compaiono **Indirizzo** e **Porta** (di solito la porta è `8888`, `8080` o `3128`). Su una rete Wi-Fi pubblica senza password, l’app chiede prima conferma perché la rete è condivisa con estranei.
3. Inserisci l’indirizzo e la porta sulla PS5 o PS4, nello stesso menu Server proxy, e scegli Usa.
4. Avvia Verifica connessione Internet sulla PlayStation. Premi **Sì, consenti** sul computer, poi ripeti Verifica connessione Internet sulla console.

**Come verificare che funzioni:** accanto all’indirizzo della console, il computer mostra **Funziona tramite questo computer.** e il test della PlayStation riesce.

Su Windows 11 24H2 o successivo puoi anche condividere la stessa VPN su una rete Wi-Fi temporanea senza impostare un proxy: avvia Proxy Workbench come amministratore, connettiti tramite un server con **Tutto il computer** e **Nascondi sempre il mio indirizzo**, premi **Condividi la VPN tramite Wi-Fi** sotto **TV e console**, collegati a quella rete sulla PlayStation e imposta il DNS manuale su `1.1.1.1` e `1.0.0.1`. In questo modo passa anche UDP (gioco online e chat vocale) e internet diretto resta bloccato se la VPN cade. Per interrompere, premi **Disattiva la condivisione Wi-Fi e ripristina le impostazioni**.

## Cosa passa e come tornare indietro

- PlayStation Store, le app video e i download dei giochi passano dalla VPN (solo TCP).
- Il gioco online usa soprattutto UDP e aggira il proxy. Per giocare online serve [un tuo server](i-have-a-key.it.md) su un router, la rete Wi-Fi temporanea su Windows 11 24H2 o successivo (descritta sopra) oppure [VPN per tutta la casa](home-gateway.it.md) su un computer Linux cablato con il tuo server (i server gratuiti vanno bene per lo store, i video e i download, non per giocare online con gli amici). Vedi [TV, console o router](tv-console-router.it.md).
- Sul telefono Android, l’autorizzazione dura solo per la sessione corrente. Se cade la VPN o il Wi-Fi, la condivisione si interrompe automaticamente. Tocca **Disconnetti** accanto al dispositivo oppure **Interrompi** per interromperla.
- Sul computer, l’accesso resta salvato sulla stessa rete domestica anche dopo il riavvio (fino a 8 dispositivi alla volta). Usa **Rimuovi** accanto al dispositivo o **Disattiva per tutti** per interromperlo.
- Quando la condivisione si interrompe o il computer è spento, la PlayStation non ha internet. Apri lo stesso menu Server proxy e impostalo su Non usare.

## Se non ha funzionato

- **Il telefono o il computer non chiede nulla.** La console deve essere sulla stessa rete domestica, non sul Wi-Fi ospiti. Se il firewall del computer chiede di consentire le connessioni in ingresso, acconsenti.
- **Funzionava, poi ha smesso.** Il router potrebbe aver assegnato un nuovo indirizzo al telefono o al computer, oppure la condivisione dal telefono potrebbe essersi interrotta. Ricontrolla sullo schermo e inserisci sulla console l’indirizzo e la porta attuali.
- **Lo store si apre, il gioco online no.** Il traffico dei giochi usa UDP e aggira il proxy. Per giocare online serve un router con un tuo server.
- **Non c’è internet dopo aver disattivato la condivisione.** Reimposta Server proxy su Non usare sulla PlayStation.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
