---
layout: guide
lang: it
title: "VPN gratis per Windows senza registrazione"
description: "Installa Proxy Workbench su Windows 10 o 11 senza account né pubblicità, verifica il file e connettiti con un pulsante."
entrance: open
order: 61
---

# VPN gratis per Windows senza registrazione

[English](free-vpn-windows.md)

Proxy Workbench è una VPN gratuita e open source per Windows 10 e 11 (64 bit), senza account, senza pubblicità e senza documenti d’identità. Premi **Connetti** e l’app cerca un server o un proxy funzionante, mantenendo le impostazioni del browser facili da ripristinare.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Come connettersi su Windows

1. Apri **Impostazioni → Sistema → Informazioni sul sistema → Tipo sistema**. Nella [pagina di download](https://proxyworkbench.com/download.it.html) scegli un file con `windows-x64` per un processore x64. Per ARM, scegli `windows-arm64` se la versione lo include. Windows 11 su ARM può eseguire anche la versione x64 tramite emulazione; Windows 10 su ARM no.
2. [Controlla l’impronta SHA-256](../program/download-warnings.md) per quel file esatto. Avvia dal tuo account il programma di installazione che termina con `setup.exe` e lascia la cartella proposta. L’installazione non richiede diritti di amministratore. Puoi anche [installare con un solo comando](connect.it.md#one-command).
3. Apri Proxy Workbench, scegli **Internet** a sinistra e premi **Connetti**.
4. Leggi l’avviso iniziale sui server gratuiti: sono gestiti da sconosciuti che vedono quali siti apri. Premi **Capito, connetti** oppure **Solo senza server altrui** per saltarli.
5. Aspetta **Sei connesso** oppure **Attivo, senza server**. Per le app fuori dal browser attiva [**Tutto il computer**](whole-computer.it.md). Premi **Disconnetti** quando hai finito.

I server gratuiti appartengono a sconosciuti: vanno bene per pagine pubbliche e video, non per password, banca o documenti di lavoro ([È sicuro?](is-it-safe.it.md)). Il codice sorgente è aperto con licenza AGPL-3.0-only.

## Perché Windows SmartScreen mostra un avviso per il programma di installazione?

SmartScreen può mostrare “Autore sconosciuto” per un programma non firmato. Se l’impronta SHA-256 corrisponde, ti fidi della fonte e l’unico avviso riguarda l’autore sconosciuto, scegli **Ulteriori informazioni → Esegui comunque**. Se l’antivirus segnala una minaccia, fermati e [controlla l’avviso](../program/download-warnings.md). Tieni sempre attiva la protezione.

## Come eseguire il file ZIP senza installarlo

Scegli **Estrai tutto** e apri `proxy-workbench-gui.exe` nella cartella estratta. Tieni insieme tutti i file, incluso l’archivio Mihomo. Se apri il programma direttamente dentro lo ZIP, ti chiede prima di estrarre i file. Per impostazione predefinita, la copia ZIP e l’app installata condividono i dati dell’utente Windows corrente in `%LOCALAPPDATA%\proxy-workbench`. Un altro utente può accedere con il proprio account Windows per avere un profilo separato.

Vuoi tenere i dati accanto al programma? Prima del primo avvio, estrai lo ZIP in una cartella locale privata fuori da OneDrive. Apri PowerShell in quella cartella ed esegui `.\proxy-workbench-cli.exe --portable`. Da quel momento la cartella contiene anche le tue impostazioni: tienila privata. Se OneDrive conserva i file solo online, scarica l’intero ZIP ed estrailo di nuovo in una cartella locale vuota.

## Come aggiornare o disinstallare

Se chiudi la scheda del browser, l’app resta in esecuzione. Salva il lavoro e premi **Disconnetti** prima di aggiornare. Se il programma di installazione chiede di chiudere l’app, **Yes** continua l’aggiornamento e **No** lascia l’app aperta. Puoi anche uscire da **Start → Quit Proxy Workbench**. Aspetta che finiscano eventuali comandi nei terminali aperti.

Quando disinstalli da **Impostazioni → App**, scegli **No** se ti chiede di eliminare i dati e vuoi conservare server e impostazioni. Per rimuovere anche quelli, prima [ripristina le impostazioni del computer ed elimina i tuoi dati](remove-the-app.it.md). Per la copia ZIP, puoi poi eliminare la cartella estratta.

## Funziona su Windows 7 o con Smart App Control?

Un PC più vecchio con Windows 7 può usare una connessione condivisa da un computer più recente sulla stessa rete di casa ([guida Windows 7](windows-7.it.md)). Se Smart App Control blocca l’app non firmata, lascialo attivo e usa un altro computer o un [telefono Android](phone-android.it.md).

## Posso far passare un solo programma Windows dalla VPN?

Sì. In **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione → Programmi**, scegli **Solo questi programmi via VPN**, aggiungi il programma e attiva **Tutto il computer, tutti i programmi (VPN)** ([dettagli](one-program.it.md)).

## Se non ha funzionato

- **L’antivirus rimuove un file che inizia con `mihomo-`.** Controlla [il nome del file e l’avviso](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Tieni sempre attivo l’antivirus.
- **Solo il browser usa la VPN.** Attiva [**Tutto il computer**](whole-computer.it.md) e conferma la richiesta di autorizzazione di Windows.
- **Dopo la sospensione o un cambio di Wi-Fi.** Aspetta che la rete si ricolleghi e controlla lo stato in **Internet**. Se la rete richiede l’accesso, segui le istruzioni dell’app. Tieni attivo l’interruttore di emergenza mentre controlli il problema.
- **Niente internet dopo un arresto anomalo o un’interruzione di corrente.** Quando esci dall’account, riavvii o spegni il computer, l’app ripristina da sola il proxy precedente. Dopo un arresto anomalo o una mancanza di corrente, riapri la stessa copia con lo stesso account Windows: l’app proverà a ripristinare il proxy precedente per la tua connessione. Se mostra un avviso di ripristino, scegli **Verifica ripristino** e controlla le impostazioni prima di premere **Ripristina impostazioni precedenti**. Se un altro programma ha cambiato il proxy, apri [Ripristina internet dopo una VPN](fix-internet.it.md) e premi **Esamina**: non modifica nulla. Non hai più l’app? In Windows apri **Impostazioni → Rete e internet → Proxy → Usa un server proxy**. Se l’indirizzo è `127.0.0.1`, disattiva il proxy.
- **L’app non si avvia con Windows.** Riattiva l’[avvio all’accesso](../program/windows-login.md) nell’app, anche se lo avevi disattivato in Gestione attività.
- **Proxy aziendale e IPv6.** Lascia come sono le impostazioni aziendali e IPv6. Se una policy o uno script di configurazione gestisce il proxy, chiedi all’amministratore come usare una VPN su quella rete.
- **I siti si aprono su Windows ma non in WSL 2.** Su Windows 11 build 22621 o successivo puoi [applicare le impostazioni per WSL 2](fix-internet.it.md#4-wsl-2-e-docker) separatamente e annullarle con **Annulla**. Salva il lavoro e riavvia WSL dopo ogni modifica.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
