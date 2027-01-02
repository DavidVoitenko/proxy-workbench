---
layout: guide
lang: it
title: "Il server Minecraft rifiuta VPN o proxy"
description: "Fai passare Minecraft direttamente mentre le altre app restano sulla VPN, su computer o Android."
entrance: open
order: 23
---

# Il server Minecraft rifiuta VPN o proxy

[English](minecraft.md)

Un server multiplayer di Minecraft rifiuta la connessione mentre una VPN o un proxy sono attivi.

Molti server multiplayer bloccano indirizzi VPN e proxy noti per fermare bot ed elusione dei ban. Anche l’[assistenza di Minecraft](https://help.minecraft.net/hc/en-us) consiglia di controllare VPN, proxy, firewall, NAT e porte quando il multiplayer non funziona. Crea un’eccezione solo se accetti di mostrare il tuo indirizzo IP al server di gioco. Anche altri programmi che usano lo stesso eseguibile Java possono passare fuori dalla VPN.

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**.
3. Su Windows o Linux, sotto **Programmi senza VPN**, premi **Scegli un programma** e aggiungi sia il launcher di Minecraft sia il file di gioco o Java che avvia (vedi [Un programma tramite VPN](one-program.it.md)).
4. Se sul Mac manca la scelta del programma, scegli **Tutti tranne** e inserisci il nome di dominio del server. Vale anche per i suoi sottodomini.
5. Premi **Salva**, riavvia Minecraft e rientra nel server.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md) e tocca **Altro**, poi **App che usano la VPN**.
2. Scegli **Tutte tranne quelle scelte** e disattiva Minecraft. Il server di gioco vedrà il tuo indirizzo. Se Android blocca le connessioni senza VPN, il gioco non avrà accesso a internet.
3. Torna indietro, tocca **Riconnetti ora** se richiesto e riavvia Minecraft.

Sul computer l’elenco delle eccezioni resta in pausa finché è attivo **Nascondi sempre il mio indirizzo**. Rispetta sempre le regole di ogni server su VPN e proxy.

## Se non ha funzionato

- Il server continua a rifiutarti. Controlla di aver aggiunto l’eseguibile Java usato dal launcher.
- Minecraft stesso è bloccato sulla tua rete. Lascia attiva la VPN, abilita **Tutto il computer** e prova **Un altro server** oppure [un tuo proxy](own-proxy.it.md) invece di escludere il gioco.
- Altri errori multiplayer. Controlla che la versione del gioco corrisponda al server e segui i consigli su account e firewall nell’[assistenza di Minecraft](https://help.minecraft.net/hc/en-us).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
