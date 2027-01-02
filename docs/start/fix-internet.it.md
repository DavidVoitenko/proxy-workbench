---
layout: guide
lang: it
title: "Risolvi internet dopo una VPN"
description: "Scopri cosa ha lasciato una VPN disattivata o rimossa su Windows, macOS o Linux, ripristina le impostazioni su tua conferma e controlla i codici errore VPN di Windows."
entrance: both
order: 6.5
---

# Risolvi internet dopo una VPN

[English](fix-internet.md)

Hai disattivato o rimosso una VPN e i siti non si aprono più. Un altro programma potrebbe aver lasciato attivo un proxy o un indirizzo DNS. Per disattivare o eliminare prima un’app VPN, vedi [Come disattivare o rimuovere qualsiasi VPN](turn-off-vpn.it.md).

**La scheda che ti serve: Risolvi internet dopo una VPN**

## 1. Esamina senza modifiche

Apri la scheda **Risolvi internet dopo una VPN** e premi **Esamina**. Il controllo resta sul tuo computer, non cambia nulla e non apre nessun sito.

Controlla:
- Proxy di sistema e selezione automatica del proxy (PAC o WPAD) su Windows, macOS e Linux.
- Indirizzi DNS, inclusi quelli che puntano a `127.0.0.1` o a un indirizzo non utilizzabile quando nessun servizio DNS è in ascolto.
- Percorsi predefiniti e schede di rete lasciati dalle app VPN.
- Servizi in background di noti strumenti VPN e proxy.
- Variabili d’ambiente proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Proxy dei servizi Windows (WinHTTP) e regole DNS di Windows (NRPT).
- App all’avvio e attività pianificate che possono riattivare il proxy.

I nomi delle app mostrati accanto a una riga sono solo indizi. La causa reale può essere diversa.

## 2. Correzione su conferma e Annulla

Dopo il controllo, l’app mostra un elenco di possibili modifiche sicure. Nulla è selezionato al posto tuo.

1. Leggi l’elenco e spunta solo i passaggi che vuoi.
2. Premi **Applica selezionati**. Prima di ogni passaggio, l’app salva il valore precedente in `~/.proxy-workbench/repair/undo.json`.
3. Per ripristinare le impostazioni, premi **Esamina**, spunta i passaggi salvati e premi **Annulla**.

Ripetere il controllo non danneggia mai i backup salvati. Se uno strumento esterno ha cambiato un’impostazione dopo il backup, l’app lascia invariati sia l’impostazione sia il backup.

**Computer aziendale o gestito.** Se sono presenti criteri di gruppo, profili MDM o regole NRPT, la scheda passa alla modalità solo controllo. Chiedi al tuo amministratore.

**Proxy Workbench stesso.** Se la connessione, la protezione o il ripristino dell’app sono attivi, la scheda esegue solo il controllo per non interferire con il proprio ripristino. Per rimuovere tutto ciò che ha impostato Proxy Workbench, vedi [Rimuovi l’app](remove-the-app.it.md).

## 3. Il proxy si riattiva da solo

Alcuni programmi riattivano il proxy di sistema all’accesso o a intervalli regolari. Il controllo segnala:
- **Windows:** elementi di avvio e attività pianificate attive i cui nomi o comandi citano una VPN o un comando di scrittura del proxy (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` o `reg add`).
- **macOS:** file plist attivi in `~/Library/LaunchAgents`.
- **Linux:** file `.desktop` attivi in `~/.config/autostart`.

Le righe indicate come scrittura del proxy significano che il comando sembra modificare le impostazioni del proxy. Apri Avvio, Utilità di pianificazione, Elementi login o l’avvio automatico del tuo ambiente desktop, trova quel nome e disattiva l’impostazione automatica del proxy nel programma.

## 4. WSL 2 e Docker

Entrambe le impostazioni sono proposte separatamente e si applicano solo se le spunti.

- **WSL 2 (Windows 11 build 22621 o successivo):** aggiunge `dnsTunneling=true` e `autoProxy=true` sotto `[wsl2]` in `~/.wslconfig`, lasciando intatti commenti, fine riga e altre sezioni. Salva il lavoro e riavvia WSL dopo aver applicato o annullato.
- **Docker:** crea `~/.proxy-workbench/repair/docker-proxy.list` per `docker run --env-file` che punta a `http://host.docker.internal:<port>`. L’app non apre mai le credenziali di Docker. Su Linux Engine aggiungi `--add-host=host.docker.internal:host-gateway`. Se hai impostato `DOCKER_HOST`, `DOCKER_CONTEXT` o `DOCKER_CONFIG`, controlla quelle impostazioni direttamente in Docker.

## 5. Codici errore VPN di Windows

Inserisci un codice nel campo **Codice errore VPN di Windows** nella scheda di riparazione, oppure esegui questo comando offline:

```sh
proxy-workbench diagnose vpn-error 809
```

Codici supportati:

- **628:** Il server ha interrotto la connessione. Apri **Impostazioni → Rete e internet → VPN**. Seleziona la connessione, verifica indirizzo e tipo di VPN con il provider e riprova.
- **691:** Accesso rifiutato. In VPN seleziona la connessione → **Opzioni avanzate** → **Cancella info di accesso**. Inserisci di nuovo i dati. Se il problema resta, verifica l’accesso con l’amministratore.
- **720:** Negoziazione del protocollo di rete non riuscita. Premi Win+R, digita `ncpa.cpl` e apri le proprietà della VPN → **Rete**. Controlla che il protocollo IPv4 o IPv6 richiesto dal provider sia attivo.
- **789:** Negoziazione di sicurezza L2TP/IPsec non riuscita. Apri le proprietà della VPN → **Sicurezza** → **Impostazioni avanzate**. Verifica metodo di autenticazione, certificato o chiave condivisa con l’amministratore.
- **806:** Il server ha risposto ma il tunnel non si è aperto. Per PPTP chiedi all’amministratore di controllare GRE (protocollo 47). Nelle impostazioni VPN scegli un altro tipo se il provider lo supporta.
- **809:** Il server VPN non ha risposto in tempo. Apri VPN → **Opzioni avanzate** → **Modifica** e controlla l’indirizzo. Per IPsec chiedi all’amministratore di controllare le porte UDP 500 e 4500.
- **868:** Il DNS non ha trovato il nome del server. Apri VPN → **Opzioni avanzate** → **Modifica** e controlla il nome. Se è corretto, premi **Esamina** nella scheda di riparazione e controlla il DNS.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
