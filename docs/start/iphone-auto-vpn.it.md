---
layout: guide
lang: it
title: "Avvio automatico VPN su iPhone: Wi-Fi sconosciute e app scelte"
description: "Crea un pulsante VPN in Comandi Rapidi e connettiti quando apri un’app o ti colleghi a una rete Wi-Fi sconosciuta."
entrance: open
order: 14.1
---

# Avvio automatico VPN su iPhone: Wi-Fi sconosciute e app scelte

[English](iphone-auto-vpn.md)

Su iPhone o iPad configura [sing-box](iphone-auto-switch.it.md) o [il tuo profilo IKEv2](iphone-built-in-vpn.it.md). Connettiti una volta, consenti la configurazione VPN e controlla che compaia in Impostazioni → VPN. Il profilo proxy Wi-Fi non crea una connessione VPN.

## Un pulsante per connetterti o cambiare VPN

1. Apri **Comandi Rapidi**, tocca **+**, cerca VPN e scegli Imposta VPN. Questa azione di sistema è disponibile da iOS 16.4. Scegli Connetti e la VPN salvata. Per gli avvii automatici usa Connetti, così una seconda esecuzione lascia la VPN attiva.
2. Chiama il comando rapido “Avvia VPN”. Tocca il pulsante play e controlla lo stato della VPN in Impostazioni. Se l’app manca nell’elenco, aprila e avvia la connessione una volta. Con [Karing](https://apps.apple.com/app/id6472431552) puoi usare anche la sua azione impostata su ON.
3. Per attivarla con un solo tocco, apri il menu del comando rapido e scegli Aggiungi alla schermata Home. Per un interruttore manuale, duplica il comando rapido e scegli Attiva/disattiva invece di Connetti. Un secondo tocco può disconnetterti e mostrare il tuo indirizzo. Tieni questo pulsante separato dalle automazioni.
4. Per passare a un’altra VPN salvata, duplica “Avvia VPN” e scegli l’altra configurazione. Per cambiare server dentro sing-box, scegli un profilo nell’app. Il profilo automatico può cambiare server da solo.

## Quando si apre un’app

1. In **Comandi Rapidi → Automazione**, tocca **+**, scegli **App** e seleziona una o più app.
2. Scegli **Viene aperta** ed **Esegui immediatamente**, se disponibili. Tocca **Avanti** e scegli “Avvia VPN”. Se vedi un’automazione vuota, aggiungi Esegui comando rapido e seleziona “Avvia VPN”.
3. Salva, apri un’app scelta e controlla Impostazioni → VPN. Questo attiva la VPN su tutto il dispositivo. La connessione può richiedere qualche istante: se anche la prima richiesta deve passare dalla VPN, connettiti prima di aprire l’app.

## Quando ti colleghi a una Wi-Fi sconosciuta

1. In **Comandi Rapidi → Automazione**, tocca **+**, scegli **Wi-Fi**, poi la connessione a una rete e Qualsiasi rete. Scegli **Esegui immediatamente**, se disponibile.
2. Apri **Nuova automazione vuota** e aggiungi Ottieni dettagli rete. Scegli Wi-Fi e Nome rete. Quando viene richiesto, consenti l’accesso così il comando rapido può leggere il nome della rete.
3. Aggiungi Se. Se Nome rete corrisponde esattamente al nome della tua rete Wi-Fi di casa, usa Interrompi comando rapido. Sotto Altrimenti aggiungi Esegui comando rapido → “Avvia VPN”. Salva. Così a casa una connessione già attiva non viene toccata. Se vuoi la VPN anche a casa, avvia “Avvia VPN” a ogni connessione Wi-Fi senza la condizione.
4. Provalo su un’altra rete di cui ti fidi. Il nome di una rete può essere copiato. Se manca l’opzione Qualsiasi rete, seleziona reti specifiche oppure avvia la VPN quando ti disconnetti dalla rete di casa. Sulle versioni meno recenti potrebbe servire una conferma a ogni esecuzione.

[Guida di Apple ai trigger di automazione](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Connetti su richiesta](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Disattivarlo

Apri **Comandi Rapidi → Automazione**, seleziona la regola e disattivala, oppure scorri verso sinistra per eliminarla. Una VPN già attiva rimane accesa. Quando vuoi tornare alla connessione normale, disconnettiti dall’app o da Impostazioni → VPN. Se la VPN si riconnette da sola, controlla Connetti su richiesta nelle impostazioni VPN oppure [rimuovi la configurazione](turn-off-vpn.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
