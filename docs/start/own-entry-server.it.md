---
layout: guide
lang: it
title: "Un tuo server d’ingresso per le reti con siti consentiti"
description: "Verifica un indirizzo prima di pagare altri server, poi collegane due per creare una via d’uscita."
entrance: expert
order: 32
---

# Un tuo server d’ingresso per le reti con siti consentiti

[English](own-entry-server.md)

Leggi prima [Si aprono solo i siti consentiti](allowed-sites-only.it.md): spiega i costi, chi saprà chi sei e perché nessuno può garantire che funzioni.

Per ora l’app conosce i siti consentiti di un solo paese e questo metodo ne ha bisogno. Negli altri paesi il primo controllo non dà una risposta chiara.

Ti servono [un tuo server all’estero](own-server.it.md) e il denaro per un secondo server nel tuo paese, il server d’ingresso. Prima di procedere, l’app verifica se la rete lascia passare il suo indirizzo.

**Il pulsante che ti serve: Verifica da questo computer**

## Cosa fare

Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Tutti i metodi e le impostazioni → Capire perché un sito non si apre**, poi **Qui si aprono solo alcuni siti**. L’app ti guiderà in sette passi.

1. **Verifica la rete.** Spegni qualsiasi VPN e collega il computer all’[hotspot del telefono](allowed-sites-only.it.md#su-un-computer). Premi **Verifica da questo computer**.
2. **Un server all’estero.** Scegli il server all’estero e premi **Continua**.
3. **A nome di chi è il server.** Leggi l’avviso. Prosegui solo se accetti: seleziona **Capisco che il provider sa chi sono** e premi **Continua**.
4. **Noleggia un server nel paese.** Ordina il più economico, pagando a ore. L’app mostra una riga che inizia con `ssh-ed25519`: incollala dove ti viene chiesta una chiave SSH. Scrivi l’indirizzo del nuovo server e premi **Continua**.
5. **Verifica il suo indirizzo.** Collega di nuovo il computer all’hotspot del telefono e premi **Verifica da questo computer**. Questa verifica è decisiva.
   - **L’indirizzo si apre.** Vai al passo 6.
   - **Non si apre.** Prima procurati un nuovo indirizzo, poi elimina il vecchio server. Altrimenti potresti ricevere di nuovo lo stesso. Scrivi il nuovo indirizzo e premi **Prendi un altro indirizzo**.
6. **Configura il server.** Collega il computer alla solita rete e premi **Inizia la configurazione**. Confronta l’impronta con quella sul sito dell’hosting. Se coincidono, premi **Sono uguali**, leggi l’elenco delle modifiche e premi **Configura il server**.
7. **Verifica i due server insieme.** Torna all’hotspot e premi **Verifica da questo computer**. Quando compare **Funziona tutto**, premi **Connetti**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: L’app indica se la rete lascia passare l’indirizzo del server d’ingresso -->

**Da sapere.** Decidi prima quanto sei disposto a perdere. L’app somma i pagamenti e mostra quanto hai speso.

## Se non ha funzionato

- **Tre indirizzi di seguito non sono passati.** Premi **Un altro provider** oppure fermati qui. Riprovare nello stesso posto di solito non serve.
- **Non riesci a verificare da questo computer.** **Chiedi a qualcuno sul posto** crea un link. L’altra persona lo apre nella sua app e ti manda la risposta.
- **Funzionava, poi ha smesso.** Riapri la stessa sezione e verifica di nuovo. L’app indica quale dei due server non risponde.
- **Hai deciso di rinunciare.** Elimina entrambi i server sui siti di hosting, altrimenti continuerai a pagarli.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
