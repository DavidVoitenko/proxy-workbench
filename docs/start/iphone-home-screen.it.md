---
layout: guide
lang: it
title: "Proxy Workbench sulla schermata Home dell’iPhone"
description: "Aggiungi l’icona in Safari, importa il profilo di un paese e connettiti con un comando rapido. Verifica quale paese vedono i siti e conserva l’ultimo risultato offline."
entrance: open
order: 14.06
---

# Proxy Workbench sulla schermata Home dell’iPhone

[English](iphone-home-screen.md)

Su iPhone o iPad apri [Proxy Workbench](https://proxyworkbench.com/my.it.html) in Safari. Tocca **Condividi → Aggiungi alla schermata Home**. Se vedi **Apri come app web**, lascia attiva l’opzione. Tocca **Aggiungi**. Apri la pagina dalla nuova icona mentre hai accesso a Internet.

Cerchiamo, verifichiamo e aggiorniamo i server. L’[app sing-box di SagerNet e dei suoi collaboratori](https://github.com/SagerNet/sing-box-for-apple) attiva la VPN. È distribuita con [licenza GPL 3 o successiva](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). I server gratuiti sono gestiti da sconosciuti che potrebbero vedere quali siti visiti. Evita di inserire password e di accedere al tuo conto bancario.

## Prima connessione

1. Tocca **Configura**, poi [**Installa sing-box dall’App Store**](https://apps.apple.com/app/id6785326793). Se hai già l’app, salta l’installazione.
2. Lascia selezionata l’opzione **Tutti i paesi** o tocca **Scegli un paese**. Tocca **Aggiungi a sing-box**, poi **Apri** e conferma l’importazione. In sing-box tocca **Import**, poi **Create**.
3. La prima volta tocca **Install Network Extension** in sing-box, poi **Consenti**, e inserisci il codice dell’iPhone. Seleziona il nuovo profilo e tocca ▶︎. Sulla pagina di configurazione tocca **Verifica VPN**.

Vuoi scegliere un paese per singoli siti o bloccare la pubblicità? Al punto 2 mantieni l’opzione **Tutti i paesi** e spunta la casella **Profilo con opzioni**. La casella è deselezionata per impostazione predefinita. La pagina controlla l’elenco su GitHub. Se il profilo non c’è, resta selezionato quello standard. Togli la spunta per tornare al profilo standard. In sing-box apri [Groups](iphone-auto-switch.it.md). Se hai già aggiunto entrambi i profili, torna a quello standard in sing-box.

## Connettersi con il pulsante grande

1. In **Comandi Rapidi** tocca **+** e cerca **sing-box**. Aggiungi **Start sing-box** e scegli il profilo Proxy Workbench che hai appena usato.
2. Chiama il comando rapido **Proxy Workbench**. Eseguilo in Comandi Rapidi e verifica la connessione in sing-box.
3. Nella nostra app web apri **Connessione con un tocco** e attiva **Usa il mio comando rapido Proxy Workbench**. Ora il pulsante **Connetti** [esegue quel comando rapido](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS potrebbe chiederti conferma. Disattiva l’opzione per ripristinare il pulsante **Configura**. Per disconnetterti, usa sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) è pensato per iOS 16 e versioni successive. Le azioni disponibili dipendono dalla versione dell’app e di iOS. Se l’azione non c’è, da iOS 16.4 in poi prova l’azione di Apple [Imposta VPN](https://support.apple.com/en-us/101583). Scegli **Connetti** e la configurazione VPN **sing-box**. Se non compare nell’elenco, connettiti in sing-box. Il link di importazione aggiunge solo un profilo.

Per cambiare paese, aggiungi il nuovo profilo e selezionalo in sing-box. Se il comando rapido indica un profilo, seleziona quello nuovo anche lì.

## Come leggere il risultato

Quando tocchi **Verifica VPN**, la pagina chiede a Cloudflare quale paese rileva dal tuo indirizzo IP. Confrontalo con il tuo. Se ripeti la verifica senza chiudere la pagina, vengono confrontati anche i due indirizzi. Il risultato è solo un indizio. La VPN può usare un server nel tuo paese e anche un proxy può cambiare l’indirizzo. Solo iOS e sing-box possono confermare se la VPN è attiva. Per saperne di più, [verifica la connessione](https://proxyworkbench.com/vpn-check.it.html).

Apri la pagina dall’icona e nella sezione **Aggiungi alla schermata Home** attiva **Conserva una copia offline**. Attendi il messaggio **Disponibile offline**. Il dispositivo conserva la pagina, il nome del profilo scelto, l’ultimo paese rilevato, l’ora della verifica e i dati pubblici sul numero di server. Non salva il tuo indirizzo IP. Disattiva l’opzione per eliminare la copia. Safari e l’app web possono avere impostazioni separate. Offline vedi solo i risultati dell’ultima verifica.

## Non funziona?

- **Stesso paese?** Il server potrebbe trovarsi nel tuo paese. Controlla il profilo e l’interruttore della VPN in sing-box. Scegli un altro paese e tocca di nuovo **Verifica VPN**.
- **Sei offline?** Collegati al Wi-Fi o attiva la rete dati cellulare e tocca **Verifica VPN**.
- **L’elenco risale a più di un giorno fa?** Tocca **Aggiorna elenco** e aggiorna il profilo in sing-box.

1. Se l’importazione non riesce, apri la sezione **Non funziona?** e copia l’indirizzo in un nuovo profilo remoto in sing-box. Chiamalo **Proxy Workbench**.
2. Se il comando rapido non funziona, controlla il nome e il profilo. Prova ad attivare la VPN in sing-box.
3. Aggiorna l’elenco dei paesi e prova un altro profilo. Vedi [VPN su iPhone senza computer](iphone-without-computer.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
