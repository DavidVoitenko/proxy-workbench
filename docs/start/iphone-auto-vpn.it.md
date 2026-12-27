---
layout: guide
lang: it
title: "Avvio automatico VPN su iPhone: Wi-Fi sconosciute e app scelte"
description: "Come attivare la VPN in automatico su iPhone con Comandi Rapidi, Connetti su richiesta e cosa supporta il nostro generatore di profili di configurazione."
entrance: open
order: 14.1
---

# Avvio automatico VPN su iPhone: Wi-Fi sconosciute e app scelte

[English](iphone-auto-vpn.md)

Senza computer, il tuo iPhone può attivare la VPN in automatico quando apri un’app scelta o lasci il Wi-Fi di casa usando l’app **Comandi Rapidi** di Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) e [Karing](https://apps.apple.com/app/id6472431552). Per tenere la VPN sempre attiva, usa **Connetti su richiesta** di iOS ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Con un’app scelta

Hiddify non ha un’azione in Comandi Rapidi per avviare il tunnel dall’esterno, quindi usa **Karing**. Connettiti una volta a mano dentro Karing così iOS salva la configurazione VPN.

1. Apri **Comandi Rapidi** e vai alla scheda **Automazione**.
2. Tocca **+** e scegli **App**.
3. Scegli l’app desiderata, lascia **Viene aperta**, scegli **Esegui immediatamente** e tocca **Avanti**.
4. Tocca **Nuova automazione vuota**, cerca **Karing**, aggiungi l’azione per attivare/disattivare la VPN e imposta **ON** su attivo.
5. Tocca **Fine**. Per disattivare la VPN quando chiudi l’app, crea una seconda automazione con **Viene chiusa** e l’interruttore impostato su disattivo.

Su alcune versioni di iOS, l’azione di Karing in Comandi Rapidi potrebbe non aggiornare lo stato: in quel caso tocca direttamente lo scudo dentro Karing.

## Su Wi-Fi sconosciute

Comandi Rapidi si attiva con reti specifiche, non con qualsiasi Wi-Fi sconosciuta, quindi indica la tua rete di casa:

1. In **Comandi Rapidi**, apri **Automazione → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Scegli la tua rete di casa, seleziona la disconnessione da essa, scegli **Esegui immediatamente** e aggiungi l’azione di **Karing** per attivare la VPN.
3. Crea una seconda automazione che disattiva **Karing** quando ti colleghi alla rete di casa.

Per tenere la VPN sempre connessa, apri **Impostazioni → VPN**, tocca la “i” accanto a **Karing** e attiva **Connetti su richiesta** (oppure **Always keep connected** dentro Karing).

Se la VPN continua ad attivarsi da sola e vuoi fermarla, vedi [Come disattivare o rimuovere qualsiasi VPN](turn-off-vpn.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
