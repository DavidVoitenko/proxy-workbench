---
layout: guide
lang: it
title: "TV, console o router"
description: "Porta la VPN sulla TV, su PlayStation, Switch, Xbox o in tutta casa."
entrance: open
order: 18
---

# TV, console o router

[English](tv-console-router.md)

Non sempre puoi installare una VPN su una console o una TV. Può aiutarti il computer o il router. Trova il tuo dispositivo.

| Dispositivo | Cosa serve | Il computer deve restare acceso? |
| --- | --- | --- |
| PlayStation, Nintendo Switch, TV con impostazione proxy | Un indirizzo del computer | Sì |
| Xbox, altre TV | Un cavo dal computer o un router | Sì, oppure un router |
| Tutta casa | Un router e un tuo server | No |

## PlayStation, Nintendo Switch o TV con impostazione proxy

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Telefono e altri dispositivi**, poi **TV e console** e **Console o TV con impostazione proxy**.
3. Premi **Mostra indirizzo e porta**.
4. Sulla console apri le impostazioni di rete, scegli la rete di casa, attiva il server proxy e inserisci questo indirizzo e la porta. Lascia vuoti il nome utente e la password.
5. Avvia il controllo della connessione sulla console. Il computer chiede se il dispositivo è tuo: premi **Sì, consenti**.
6. Avvia di nuovo il controllo sulla console.

Da quel momento il negozio, i video e i download passano dal computer. I giochi online di solito lo evitano: per quelli serve un router. Quando il computer è spento, disattiva il proxy anche sulla console, altrimenti non avrà internet.

## Un’altra TV o una Xbox

- Collega il computer alla TV con un cavo HDMI e avvia il video sul computer.
- Il pulsante per trasmettere il video non serve: la TV lo carica da sola, senza passare dalla VPN. Proietta invece tutto lo schermo.
- Xbox non ha un’impostazione proxy. Serve un router.

## Per chi se ne intende: un router

Il router ha bisogno di [un tuo server](i-have-a-key.it.md). I server gratuiti si fermano spesso e tutta la casa resterebbe senza internet. In **Telefono e altri dispositivi → Router** l’app crea un file per un router con WireGuard o OpenClash e spiega come usarlo.

## Se non ha funzionato

- **Il computer non chiede nulla.** La console deve essere sulla stessa rete di casa. La rete ospiti separa i dispositivi. Se il computer chiede di consentire le connessioni in ingresso, accetta.
- **Funzionava, poi ha smesso.** Il router ha assegnato al computer un altro indirizzo. La pagina mostra quello nuovo: inseriscilo sulla console.

Qualcosa non funziona? Chiedi a un’IA o [scrivi al progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
