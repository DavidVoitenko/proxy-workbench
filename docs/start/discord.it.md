---
layout: guide
lang: it
title: "Discord: voce e condivisione schermo"
description: "Risolvi gli errori vocali di Discord con una VPN che supporta UDP e fai passare solo Discord dalla VPN."
entrance: open
order: 33
---

# Discord: voce e condivisione schermo

[English](discord.md)

La chat di Discord non si apre, la voce resta bloccata su RTC Connecting o No Route, oppure la condivisione dello schermo non funziona.

La pagina [Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) spiega che la voce di Discord richiede UDP e funziona solo con VPN che supportano UDP. Un proxy per il solo browser non trasporta il traffico vocale di Discord.

## Solo Discord tramite la VPN (Windows e Linux)

1. Apri Proxy Workbench e scegli **Internet**. Premi **Tutti i metodi e le impostazioni**, poi **Scegliere quali siti passano dalla connessione**.
2. Continua solo se gli altri programmi possono usare il tuo indirizzo reale. In **Programmi** seleziona **Solo questi programmi via VPN**, premi **Scegli un programma** e indica Discord (se gli aggiornamenti lo mettono in una cartella con il numero di versione, scegli l’eseguibile di Discord al suo interno).
3. Attiva **Tutto il computer, tutti i programmi (VPN)** così l’app può instradare per singolo programma e trasportare UDP.
4. Premi **Salva**, poi **Connetti** ([Scegli cosa passa dalla VPN](whole-computer.it.md)).

Se il tuo Mac non ha la scelta dei programmi, attiva **Tutto il computer** per le chiamate vocali oppure usa **Solo i siti del mio elenco** per la chat nel browser.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md), tocca **Per tutto** e scegli **Chiamate** (oppure apri **Altro** → **Giochi e chiamate**).
2. Tocca **Connetti**. Se accetti che le altre app si colleghino direttamente e mostrino il tuo indirizzo ai siti, apri **Altro → App che usano la VPN → Solo quelle scelte** e lascia selezionato solo Discord.
3. Torna indietro e tocca **Riconnetti ora**, se richiesto. Se Android blocca le connessioni senza VPN, le altre app non avranno accesso a internet.

Alcuni server gratuiti bloccano UDP. Per chiamate lunghe e condivisione dello schermo, valuta un [tuo server](own-server.it.md). Non inserire la password di Discord su server pubblici gratuiti ([Quanto è sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- La voce resta su RTC Connecting o No Route. Controlla che **Tutto il computer** sia attivo, poi premi **Un altro server** per trovarne uno che lasci passare UDP.
- Discord ha smesso di funzionare dopo un aggiornamento. Un aggiornamento può spostare il file del programma. Rimuovi la vecchia riga e seleziona il nuovo file di Discord.
- La voce funziona solo nel browser. Controlla le regole del firewall o dell’antivirus locale per Discord, come suggerito dall’[assistenza di Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
