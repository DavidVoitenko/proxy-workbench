---
layout: guide
lang: it
title: "Un tuo server d’ingresso dove si aprono solo i siti consentiti"
description: "Prova un indirizzo prima di spendere altro, poi unisci due server in un’unica via d’uscita."
entrance: open
order: 10
---

# Un tuo server d’ingresso dove si aprono solo i siti consentiti

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Prima leggi [Si aprono solo pochi siti consentiti](allowed-sites-only.it.md): spiega quanto costa, chi saprà chi sei e perché nessuno può garantire il risultato.

Ti servono [una chiave per un server all’estero](own-server.it.md) e i soldi per un secondo server nel tuo paese. Prima che tu vada avanti, l’app verifica se la rete lascia passare il suo indirizzo.

**Il pulsante che ti serve: Verifica da questo computer**

## Cosa fare

Scegli **Internet aperto**, poi **Perché questo sito non si apre?** e **Qui si aprono solo alcuni siti**. L’app ti guida in sette passaggi.

1. **Verifica la rete.** Spegni qualsiasi VPN e collega il computer all’[hotspot del telefono](allowed-sites-only.it.md#cosa-controllare-prima). Premi **Verifica da questo computer**.
2. **Un server all’estero.** Scegli la chiave del tuo server all’estero e premi **Continua**.
3. **A nome di chi è il server.** Leggi l’avviso. Vai avanti solo se ti sta bene: metti la spunta su **Capisco che il provider sa chi sono** e premi **Continua**.
4. **Noleggia un server nel paese.** Ordina il più economico, con pagamento a ore. L’app mostra una riga che comincia con `ssh-ed25519`: incollala nel punto dell’ordine in cui ti chiedono una chiave SSH. Scrivi l’indirizzo del nuovo server e quanto hai pagato, poi premi **Continua**.
5. **Verifica il suo indirizzo.** Torna all’hotspot del telefono e premi **Verifica da questo computer**. È questa la verifica decisiva.
   - **L’indirizzo si apre.** Vai al passaggio 6.
   - **Non si apre.** Prima ordina un nuovo indirizzo e solo dopo elimina il vecchio server. Altrimenti potresti ricevere di nuovo lo stesso. Poi scrivi il nuovo indirizzo e premi **Prendi un altro indirizzo**.
6. **Configura il server.** Ricollega il computer alla rete che usi di solito e premi **Inizia la configurazione**. Confronta l’impronta con quella sul sito dell’hosting. È la stessa? Premi **Sono uguali**, leggi l’elenco delle modifiche e premi **Configura il server**.
7. **Verifica i due server insieme.** Torna all’hotspot e premi **Verifica da questo computer**. Quando vedi **Funziona tutto**, premi **Connetti**.

<!-- screenshot: ../assets/screenshots/open/entry-check.it.png | alt: L’app mostra se la rete lascia passare l’indirizzo del server d’ingresso -->

L’app somma quello che hai pagato, così vedi quanto hai speso.

## Se non ha funzionato

- **Tre indirizzi di fila non sono passati.** Scegli **Un altro provider** o fermati qui. Riprovare con lo stesso provider serve di rado.
- **Non puoi verificare da questo computer.** Il pulsante **Chiedi a qualcuno sul posto** crea un link. Quella persona lo apre nella propria app e ti manda la risposta.
- **Funzionava e poi ha smesso.** Apri la stessa sezione e ripeti la verifica. L’app dice quale dei due server non risponde.
- **Vuoi lasciar perdere.** Elimina entrambi i server sui siti delle aziende di hosting, altrimenti continuerai a pagare.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
