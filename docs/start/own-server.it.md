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

## Tre modalità di connessione su un solo server

Scegli questa installazione al posto del pulsante qui sopra se vuoi ingressi di riserva per un computer e un telefono Android. Un solo indirizzo ospita VLESS Reality con scambio chiavi ML-KEM-768 e X25519, Hysteria 2 con offuscamento Salamander e AmneziaWG. Cambiare ingresso non serve se viene bloccato l’intero indirizzo.

Sul computer, apri la cartella del codice sorgente di Proxy Workbench. Servono Python 3.11 o successivo con i pacchetti indicati in `requirements.txt`, OpenSSH e la versione di Go indicata in `native/android-vpn/engine/go.mod`. Go serve solo per l’installazione. Sul server servono Debian o Ubuntu, un processore x86-64 o ARM64, Python 3, systemd e nftables o iptables.

Nella finestra 4.6 apri **Configura il mio server**. Sotto **Metodo di installazione** scegli **Il tuo server con tre modalità di connessione**. Se mancano Go o i file sorgente, scegli **Scegli l’installazione standard**.

1. Compila i campi come sopra. Premi **Guarda cosa cambierà**. Con la VPN disconnessa, l’app verifica direttamente il sito di copertura e richiede la chiave al server se lasci vuoto il campo.
2. Controlla le porte, i programmi e l’impronta SSH. Se l’impronta corrisponde a quella nel pannello dell’hosting, conferma le modifiche e premi **Configura le tre modalità di connessione**. L’app aspetta la conferma prima di accedere.
3. Per il computer, premi **Copia le tre chiavi** e incolla la riga nel campo della chiave. Sul telefono, inquadra il suo codice QR. Premi **Nascondi le chiavi**. Entrambi i set restano nella cartella mostrata sullo schermo.

### Dal terminale

Sostituisci `SERVER` con l’indirizzo del server e `COVER` con il nome di un sito di copertura senza `https://`. Esegui questo comando sul computer.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Confronta l’impronta SSH con il pannello dell’hosting. Se corrisponde, scrivi `yes`. I valori predefiniti sono `root`, porta 22 e `~/.ssh/id_ed25519`. Per cambiarli, aggiungi `--user ubuntu`, `--ssh-port 2222` o `--identity PATH` con i tuoi valori a ogni comando. L’utente deve avere accesso da amministratore senza richiesta di password.
2. Controlla le modifiche. Le porte predefinite sono 443 per TCP e UDP e 51820 per UDP. Per usarne altre, usa `--port` e `--awg-port`. Il programma modifica il firewall del server. Se il tuo hosting ha un firewall separato, apri le stesse porte anche lì. Scrivi `yes` per installare. Il computer scarica gli eventuali moduli Go mancanti e il server scarica Mihomo da GitHub. Entrambi i servizi funzionano con un account separato chiamato `pwb-strong`.
3. Apri la cartella mostrata. Incolla l’intera riga di `computer.txt` nel campo della chiave sotto **Internet**. Per il cambio automatico, seleziona **Il primo che funziona, nell’ordine**. Su Android, apri lo scanner QR in Workbench VPN e inquadra `phone.svg` sullo schermo del computer. Controlla che ci siano tre voci e lascia attiva la selezione automatica. Se nel tuo elenco ci sono già altri server, l’app potrebbe scegliere anche quelli.
4. Ogni dispositivo ha il proprio set. I relativi file `.txt` e `.svg` danno lo stesso accesso. Trattali come password e non metterli in cartelle condivise.

### Cambiare porte, sito di copertura e chiavi

Scegli due nuove porte libere e sostituisci `NEW-COVER` con il nome di un altro sito.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

Gli ingressi precedenti restano aperti. Aggiungi i nuovi set su entrambi i dispositivi e prova i nuovi ingressi uno per uno. Le vecchie chiavi restano valide finché non le rimuovi. Poi scegli un comando.

- Per rimuovere i vecchi ingressi e tenere quelli nuovi, esegui `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`.
- Per tenere solo gli ingressi precedenti, esegui `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`.

### Aggiornamenti e rimozione

Gli aggiornamenti automatici sono disattivati. Esegui `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` per controllare ogni giorno nell’elenco del progetto su GitHub se è disponibile un nuovo Mihomo. Il server verifica i codici SHA-256 dell’archivio e del programma e controlla la configurazione. Il riavvio può interrompere le connessioni Reality e Hysteria 2. Se la nuova versione non riesce ad aprire le porte, viene ripristinata quella precedente. Una nuova installazione ricompila AmneziaWG separatamente. Per disattivare gli aggiornamenti, esegui `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`.

Esegui `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` per rimuovere dal server i servizi, il timer, i file, le regole del firewall e l’account di questa installazione. Elimina le vecchie voci e i file sui tuoi dispositivi e chiudi le eventuali porte che hai aperto nel pannello dell’hosting. I costi dell’hosting continuano finché non disdici il noleggio.

## Se non ha funzionato

- **«Impossibile lavorare con il server».** Controlla l’indirizzo. Alcune aziende usano un nome diverso da `root`, per esempio `ubuntu`: scrivilo in **Utente**.
- **Hai ricevuto solo una password.** Apri la console del server sul sito dell’hosting e accedi. Esegui questo comando, sostituendo `LINE` con la tua riga: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Il sito dell’hosting non mostra un’impronta.** Nella stessa console esegui `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **«Questo sito di copertura non va bene».** Inserisci un altro sito grande.
- **Funzionava, poi ha smesso.** Premi **Verifica il server**. Se funziona, potrebbero aver bloccato l’indirizzo: chiedi all’hosting di cambiarlo.
- **Non ti serve più.** Premi **Rimuovi dal server**. Poi elimina il server sul sito dell’hosting, altrimenti continuerai a pagarlo.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
