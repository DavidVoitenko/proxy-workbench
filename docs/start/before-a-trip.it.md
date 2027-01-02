---
layout: guide
lang: it
title: "Preparati prima di un viaggio"
description: "Salva l’app, una riserva di server e i file offline finché la tua rete normale funziona ancora."
entrance: open
order: 35
---

# Preparati prima di un viaggio

[English](before-a-trip.md)

Stai per partire verso un posto dove la pagina di download o i server abituali potrebbero essere bloccati, quindi vuoi avere pronti in anticipo l’app e server funzionanti.

## Crea un pacchetto viaggio in un clic

1. Apri **Strumenti** e premi **Pacchetto viaggio**.
2. Scegli il paese di destinazione, il formato (**Archivio ZIP** o **Cartella**), gli installer che ti servono (Windows, Mac, Linux, Android) e lascia selezionato **Aggiungi file di configurazione per iPhone** se porti con te un iPhone.
3. Premi **Mostra dimensione e contenuto**. L’app mostra la dimensione totale, quanto c’è da scaricare e il metodo di verifica prima di scaricare qualsiasi cosa. Gli installer già verificati su questo computer vengono riutilizzati senza scaricarli di nuovo.
4. Premi **Crea pacchetto**. L’app:
   - salva elenchi recenti di server firmati (`servers/`) dando priorità al paese scelto, più un file cifrato `.pwopen` (la password compare separatamente e **non** viene salvata nel pacchetto);
   - scarica gli installer scelti, li confronta con i codici di controllo SHA-256 della versione rilasciata e verifica il tipo di ogni file (`installers/`);
   - aggiunge i profili per iPhone (`iphone/`: sing-box JSON e Clash YAML);
   - scrive un breve promemoria nella tua lingua (`README-<lang>.html` e `README-<lang>.txt`) più `SHA256SUMS.txt`.
5. Annota la password del file `.pwopen` separatamente su carta e copia la cartella o lo ZIP su una chiavetta USB o sul telefono.

Lo stesso strumento funziona da riga di comando (sostituisci `XX` con il codice paese ISO di due lettere):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Se hai già un file `.pwpack` ([Passa l’app senza internet](without-internet.it.md)), aggiungi `--pack file.pwpack` per creare il pacchetto senza scaricare di nuovo.

## Passaggi manuali

1. Aggiorna Proxy Workbench sul computer e sul telefono Android finché hai ancora una connessione normale. Salva il file di installazione su una chiavetta USB o sul telefono dalla [pagina di download](https://proxyworkbench.com/download.it.html) e [controlla la sua impronta](../program/download-warnings.md).
2. Apri **Internet → Paese** (su Android: **Paesi**), prova un paio di paesi che potrebbero servirti e tocca la stella sui server funzionanti, così l’app li proverà per primi ([Scegli un paese](choose-country.it.md)).
3. Crea una riserva su una rete Wi-Fi normale: sul computer premi **Connetti** una volta e consenti i server gratuiti con **Capito, connetti**, così l’app salva fino a 200 server; su Android apri **Altro → Reti chiuse** e tocca **Prepara** ([Si aprono solo i siti consentiti](allowed-sites-only.it.md)).
4. Se hai un tuo server, aggiungilo in **Ho un proxy personale** e controlla che si connetta ([Collega il tuo server](i-have-a-key.it.md)). I server gratuiti cambiano spesso e non sono sicuri per password o servizi bancari.
5. Crea un file di backup offline `.pwopen` in **Tutti i metodi e le impostazioni → Condividi l'app → GitHub non si apre? → Passala senza internet → Crea un file**, e annota la password separatamente su carta ([Passa l’app senza internet](without-internet.it.md)).
6. Se vuoi la protezione automatica sul Wi-Fi di bar e hotel, apri **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione → Reti sconosciute** e attiva **Attiva la VPN nelle reti che non ho segnato come mie**. Prima di partire controlla le regole locali ([Una VPN è legale dove vivi?](is-vpn-legal.it.md)).

## Se non ha funzionato

- **La riserva è vuota o vecchia.** Consenti i server gratuiti una volta su una rete Wi-Fi normale sul computer, oppure tocca di nuovo **Prepara** su Android prima di partire.
- **Dopo l’arrivo la pagina di download non si apre.** Installa l’app dalla chiavetta USB o dal file `.pwopen`, oppure condividila da un secondo dispositivo via Wi-Fi ([Passa l’app senza internet](without-internet.it.md)).
- **La tua destinazione limita l’uso delle VPN.** Controlla prima le leggi locali e tieni spenta l’app dove è richiesto ([Una VPN è legale dove vivi?](is-vpn-legal.it.md)).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
