---
layout: guide
lang: it
title: "Steam Deck: primo aggiornamento e VPN in Gaming Mode"
description: "Aggiorna un nuovo Steam Deck su una rete con VPN e mantieni attiva una VPN WireGuard in Gaming Mode senza modificare SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: primo aggiornamento e VPN in Gaming Mode

[English](steam-deck.md)

Un nuovo Steam Deck non riesce a scaricare il primo aggiornamento in una rete limitata oppure la VPN si stacca quando torni in Gaming Mode.

## Primo avvio e aggiornamento

La schermata iniziale non ha un campo proxy e un normale hotspot Android salta la VPN. Collega lo Steam Deck a una rete che passa già dalla VPN:

- Un [router con il tuo server](home-router.it.md) oppure un [gateway domestico su Linux](home-gateway.it.md).
- Un computer Windows con Proxy Workbench, **Tutto il computer** attivo e condivisione internet configurata per l’hotspot (vedi [Xbox](xbox.it.md)).

Secondo la [guida di Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), i modelli LCD arrivano in modalità di conservazione della batteria: collega brevemente l’alimentatore prima di accendere il Deck.

## VPN in Gaming Mode

Se aggiungi un profilo WireGuard in Desktop Mode, questo resta in NetworkManager senza modificare i file di sistema in sola lettura di SteamOS ([FAQ di Steam Deck Desktop](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Premi STEAM → Accensione → Passa al desktop (il trackpad destro muove il mouse; STEAM + X apre la tastiera).
2. Salva un file `.conf` di WireGuard per [il tuo server](i-have-a-key.it.md) e copialo sullo Steam Deck.
3. Apri Impostazioni di sistema → Connessioni (o Rete) → + → Importa connessione VPN, seleziona il file `.conf` e salva.
4. Fai clic su Connetti sulla nuova connessione VPN e controlla che un sito si apra nel browser.
5. Fai doppio clic su Torna alla modalità di gioco sul desktop. Controlla che la VPN sia ancora attiva dopo il cambio di modalità. Non dare per scontato che resti attiva dopo la sospensione o il riavvio. Per disattivarla, torna in Desktop Mode e disconnettiti.

Senza un tuo server, puoi impostare un proxy HTTP/HTTPS manuale nelle impostazioni di rete in Desktop Mode usando **Indirizzo** e **Porta** di [Condividi la VPN su Android](share-from-phone.it.md) o di un computer. Solo le app che usano il proxy inviano il traffico TCP attraverso di esso. I giochi online su UDP possono esporre il tuo indirizzo.

## Se non ha funzionato

- La VPN scompare dopo la sospensione o un aggiornamento. Passa a Desktop Mode e riconnetti il profilo WireGuard salvato. Non installare strumenti VPN tramite `pacman`, perché gli aggiornamenti di SteamOS cancellano le modifiche di sistema.
- Niente internet dopo aver fermato la condivisione. Disattiva il proxy manuale nelle impostazioni di rete in Desktop Mode.
- Il primo aggiornamento si blocca. Prova un adattatore Ethernet cablato collegato a un router con VPN oppure un server più vicino.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
