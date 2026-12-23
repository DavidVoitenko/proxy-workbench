---
layout: guide
lang: it
title: "Configurare un tuo server"
description: "Noleggia un piccolo server all’estero: l’app lo trasforma nella tua via d’uscita privata."
entrance: open
order: 8
---

# Configurare un tuo server

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Noleggi un piccolo server in un altro paese e l’app lo configura. Non lo usa nessun altro.

> **Questa guida è più difficile delle altre.** Devi scrivere due comandi e pagare un’azienda di hosting. Non hai mai aperto un terminale? Chiedi a chi l’ha già fatto di sedersi accanto a te.

**Il pulsante che ti serve: Configura il server**

## Cosa fare

1. Apri Terminale su Mac o PowerShell su Windows. Scrivi `ssh-keygen -t ed25519` e premi Invio finché non smette di fare domande. Così crei il file della chiave, che si usa al posto di una password. Se ti chiede di sovrascrivere un file, scrivi `n`: vuol dire che ne hai già uno.
2. Scrivi `cat ~/.ssh/id_ed25519.pub`. Vedi una riga che comincia con `ssh-ed25519`. Copiala.
3. Ordina un server all’estero, il più piccolo, con **Debian** o **Ubuntu**. Prima guarda il prezzo mensile e informati se l’azienda accetta la tua carta. Paga mese per mese, non per un anno. Incolla la riga nel punto dell’ordine in cui ti chiedono una chiave SSH.
4. In Proxy Workbench scegli **Internet aperto**, poi **Altro** in fondo e **Il tuo server**.
5. Incolla l’indirizzo del nuovo server in **Indirizzo del server**. In **File della chiave SSH su questo computer** scrivi `~/.ssh/id_ed25519`.
6. In **Sito di copertura** scrivi un grande sito estero che da te si apre. Gli estranei vedranno quello al posto del tuo server.
7. Premi **Guarda cosa cambierà**. Vedi un elenco di modifiche e l’impronta del server.
8. Confronta l’impronta con quella sul sito dell’hosting. È diversa? Fermati qui.
9. Premi **Configura il server** e aspetta la scritta **Fatto**.
10. Premi **Connetti** in alto.

<!-- screenshot: ../assets/screenshots/open/own-server-review.it.png | alt: L’elenco delle modifiche sul server e la sua impronta -->

- Il file `id_ed25519` apre il tuo server. Non mandarlo mai a nessuno.
- L’azienda di hosting sa chi paga il server.
- In seguito l’indirizzo può essere bloccato, e nessuno può prometterti il contrario.

## Se non ha funzionato

- **«Impossibile lavorare con il server».** Controlla l’indirizzo. Alcune aziende di hosting usano un altro nome al posto di `root`, per esempio `ubuntu`: scrivilo in **Utente**.
- **Ti hanno dato solo una password.** Sul sito dell’hosting apri la console del server e accedi. Esegui questo comando mettendo la tua riga del passaggio 2 al posto di `LINE`: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Il sito dell’hosting non mostra l’impronta.** Nella stessa console esegui `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **«Questo sito di copertura non va bene».** Scrivi un altro grande sito.
- **Funzionava e poi ha smesso.** Premi **Verifica il server**. Se il server funziona, forse il suo indirizzo è bloccato: chiedine un altro all’azienda di hosting.
- **Non ti serve più.** Premi **Rimuovi dal server**. Poi elimina il server sul sito dell’hosting, altrimenti continuerai a pagare.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
