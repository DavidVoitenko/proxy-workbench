---
layout: manual
lang: it
title: "Inizia a usare Proxy Workbench"
description: "Installa l’app, verifica il primo elenco, collega il gateway locale ed esporta i proxy funzionanti. Guida breve in italiano."
back_to_top: "Torna su"
all_guides: "Tutte le guide"
---

# Inizia a usare Proxy Workbench

*Italiano · [Manuale completo in inglese](manual.en.md). Questa è una versione breve. In caso di differenze fa fede la versione inglese.*

[Installazione](#install) · [Prima verifica](#check) · [Gateway](#gateway) · [Esportazione](#export) · [Risoluzione dei problemi](#help)

<a id="install"></a>

## Installare Proxy Workbench

> **Questi installer non sono firmati.** Confronta lo SHA-256 con un valore attendibile per lo stesso file. Se è diverso o non è disponibile, non aprire il file. [Avvisi sui download](download-warnings.it.md). Un checksum non verifica l'identità dell'autore.

- **Mac con chip della serie M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portatile](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Wheel Python](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Archivio completo dei sorgenti](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Esegui il backup del tuo workspace prima dell'installazione. Su Windows 11 ARM64 l'icona nell'area di notifica potrebbe non comparire all'accesso. Premi **Alt+Tab** per selezionare la finestra di Proxy Workbench o avvia di nuovo l'app.

**Installa il wheel.** Dopo aver verificato lo SHA-256, attiva un ambiente virtuale con Python 3.11+. Esegui questi comandi nella cartella dei download.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

Su Linux, o su un altro computer con Python 3.11+, Git e pipx, installa i sorgenti dal tag e avvia l'app desktop.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Se dopo l'installazione l'eseguibile non viene trovato, esegui `pipx ensurepath`, poi apri un nuovo terminale. In un checkout dei sorgenti esistente usa `Start.bat`, `Start.command` o `./run.sh`.

<a id="check"></a>

## Prima verifica

1. Usa un elenco sotto il tuo controllo. In **Sorgenti** aggiungi un indirizzo senza password. Per gli account con credenziali usa **I miei proxy** in un [checkout dei sorgenti](personal.md).
2. In **Scansione** scegli una pagina HTTPS che hai il permesso di verificare. Seleziona lo stato previsto. Se la pagina può restituire un errore con HTTP 200, richiedi anche un breve testo che compare solo in una risposta riuscita.
3. Avvia la verifica. Apri **Risultati → Fresco** ed espandi una risposta. Accertati che il servizio abbia risposto come previsto. Una connessione riuscita, da sola, non basta.
4. Copia un proxy valido o esportalo. Se l'elenco è corto, esamina gli errori e il filtro per paese prima di aggiungere altre verifiche.

![Tabella dei risultati con stati e latenza](assets/screenshots/results-dark.png)

Per un elenco locale senza credenziali nella CLI, sostituisci il nome del file e l'URL con i tuoi. Il comando crea una cartella di dati separata.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Collegare un'applicazione

Apri **Gateway**, avvia il listener locale e copia l'indirizzo mostrato. Inseriscilo nelle impostazioni proxy della tua applicazione. I valori tipici sono `http://127.0.0.1:8899` e `socks5h://127.0.0.1:8899`. Usa la porta effettiva mostrata nell'app. Tieni disattivato l'accesso dalla LAN, a meno che tu non voglia espressamente condividerlo.

Prova una tua pagina da quell'applicazione. Se un browser non riesce a connettersi, controlla che il gateway abbia almeno un proxy valido al momento e che sia ancora in esecuzione. Quando arresti il listener, ripristina l'impostazione proxy precedente del browser. Fai passare il traffico sensibile solo attraverso endpoint attendibili.

<a id="export"></a>

## Esportare i risultati

In **Risultati**, applica prima i filtri e controlla il conteggio. Scegli TXT per avere un indirizzo per riga, CSV per una tabella o JSON per un altro programma. I file esportati riportano i dati al momento dell'esportazione. Prima di usare un vecchio file, controlla di nuovo che i dati siano ancora freschi. Non inserire credenziali, elenchi privati o report diagnostici nelle issue pubbliche.

Per esportare di nuovo le misurazioni esistenti senza una nuova verifica, usa la stessa directory di prima.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Risoluzione dei problemi

### L'avanzamento si blocca quando misuro la velocità

Al primo passaggio lascia vuoto l'URL per il test di velocità. Misura solo una piccola selezione usando un file di tua proprietà. In un checkout dei sorgenti, limita sia i byte sia il tempo totale di download, per esempio `--speedtest-bytes 5000000 --speedtest-timeout 12`. Il timer copre l'intero download, compresi i trasferimenti lenti ma continui. [Limiti di velocità](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Non compaiono risultati freschi

Controlla la destinazione originale, la risposta prevista, l'ora dell'ultima verifica e il profilo selezionato. Se la destinazione restituisce 429 o 503, rispetta l'attesa suggerita. Se un solo accesso non riesce, controlla l'account e la data di scadenza nel relativo archivio privato. [Messaggi di errore](error-messages.md) · [Guida dettagliata](guide.md)

Solo in inglese: [API locale](manual.en.md#api) · [domande frequenti](manual.en.md#faq) · [opzioni avanzate in ogni sezione](manual.en.md)
