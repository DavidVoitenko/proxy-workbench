---
layout: guide
lang: it
title: "Configura un tuo server"
description: "Noleggia un piccolo server e l’app lo trasforma in una VPN riservata a te."
entrance: expert
order: 31
---

# Configura un tuo server

[English](own-server.md)

Per chi se ne intende. Noleggi un piccolo server in un altro paese e l’app lo configura. Lo userai solo tu e avrai tutta la sua velocità.

> **È più difficile delle altre guide.** Dovrai scrivere due comandi e pagare un’azienda di hosting, cioè un’azienda che noleggia server. Non hai mai usato il terminale? Chiedi a qualcuno di aiutarti di persona.

**Il pulsante che ti serve: Configura il server**

## Prima noleggia il server

1. Apri Terminale su Mac o PowerShell su Windows. Scrivi `ssh-keygen -t ed25519` e premi Invio finché smette di fare domande. Verrà creato un file che apre il server al posto della password. Se ti chiede di sovrascrivere un file, scrivi `n`: ne hai già uno.
2. Scrivi `cat ~/.ssh/id_ed25519.pub`. Vedrai una riga che inizia con `ssh-ed25519`. Copiala.
3. Ordina il server più piccolo all’estero con **Debian** o **Ubuntu**. Controlla prima il prezzo mensile e paga al mese, non all’anno. Incolla la riga nel campo della chiave SSH.

## Poi lascia configurare il server all’app

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Premi **Tutti i metodi e le impostazioni**, poi **Per chi se ne intende** e **Configura il mio server**.
3. Incolla l’indirizzo del nuovo server in **Indirizzo del server**. In **File della chiave SSH su questo computer**, scrivi `~/.ssh/id_ed25519`.
4. In **Sito di copertura**, scrivi l’indirizzo di un grande sito estero che si apre da te. Gli altri vedranno quel sito al posto del tuo server.
5. Premi **Guarda cosa cambierà**. Confronta l’impronta con quella sul sito dell’hosting. Se è diversa, fermati.
6. Premi **Configura il server** e aspetta che compaia **Completato**.
7. Premi **Connetti**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Modifiche previste sul server e relativa impronta -->

**Da sapere.** L’azienda di hosting sa chi paga e in futuro l’indirizzo potrebbe essere bloccato. Il file `id_ed25519` apre il tuo server: non mandarlo a nessuno.

## Se non ha funzionato

- **«Impossibile lavorare con il server».** Controlla l’indirizzo. Alcune aziende usano un nome diverso da `root`, per esempio `ubuntu`: scrivilo in **Utente**.
- **Hai ricevuto solo una password.** Apri la console del server sul sito dell’hosting e accedi. Esegui questo comando, sostituendo `LINE` con la tua riga: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Il sito dell’hosting non mostra un’impronta.** Nella stessa console esegui `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **«Questo sito di copertura non va bene».** Inserisci un altro sito grande.
- **Funzionava, poi ha smesso.** Premi **Verifica il server**. Se funziona, potrebbero aver bloccato l’indirizzo: chiedi all’hosting di cambiarlo.
- **Non ti serve più.** Premi **Rimuovi dal server**. Poi elimina il server sul sito dell’hosting, altrimenti continuerai a pagarlo.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
