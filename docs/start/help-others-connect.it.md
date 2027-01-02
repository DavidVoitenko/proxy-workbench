---
layout: guide
lang: it
title: "Aiuta altri a raggiungere internet"
description: "Esegui un supporto Snowflake per Tor da Proxy Workbench con limiti giornalieri e orari."
entrance: expert
order: 33.5
---

# Aiuta altri a raggiungere internet

[English](help-others-connect.md)

La tua connessione è aperta e vuoi aiutare persone in reti limitate a raggiungere Tor senza che i siti vedano il tuo indirizzo IP.

1. Installa `snowflake-proxy` dal Tor Project. Segui la [guida per la versione autonoma di Snowflake](https://community.torproject.org/relay/setup/snowflake/). Se preferisci non installare un programma separato, puoi usare invece l’estensione per browser di [Snowflake](https://snowflake.torproject.org/). I passi successivi riguardano il programma autonomo.
2. Apri la pagina di aiuto in Proxy Workbench. Vai in **Internet → Tutti i metodi e le impostazioni → Con altre persone → Aiuta persone che non conosci**.
3. Seleziona il file del programma. Se Proxy Workbench non ha trovato `snowflake-proxy` automaticamente, premi **Scegli…** e seleziona il file. Se non ce l’hai ancora, nella sezione trovi **Apri il sito Snowflake**.
4. Scegli i limiti. Inserisci **Persone contemporaneamente** (da 1 a 100), un limite facoltativo di **Traffico al giorno, MB** e orari locali facoltativi (**Da che ora** e **Fino a che ora**). Lascia deselezionate le caselle su batteria e connessione a consumo per mettere in pausa l’aiuto automaticamente.
5. Leggi gli avvisi e attivalo. Premi **Guarda cosa cambierà**, leggi gli avvisi (le persone che aiuti e il Tor Project vedono il tuo indirizzo IP; i siti vedono un server di uscita Tor; l’invio di dati (upload) potrebbe rallentare), spunta **Ho letto e voglio aiutare** e premi **Inizia ad aiutare**.
6. Ferma o modifica i limiti in qualsiasi momento. Premi **Smetti di aiutare** per mettere in pausa e cambiare le impostazioni. Per aiutare direttamente un amico o passare l’app offline, vedi [Condividi la tua connessione con una persona vicina](help-relatives.it.md) e [Passa l’app senza internet](without-internet.it.md).

## Se non ha funzionato

Assicurati di aver scelto il file eseguibile `snowflake-proxy`. Compila entrambi i campi orari oppure lasciali entrambi vuoti per aiutare tutto il giorno. Un NAT restrittivo o un firewall possono bloccare i collegamenti (relay); trovi altre opzioni in [Dai accesso ad altri](../vpn/access-for-others.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
