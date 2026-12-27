---
layout: guide
lang: it
title: "VPN per tutta la casa: console, TV, iPhone"
description: "Collega PlayStation, Xbox, Switch, Apple TV, TV o telefono tramite un unico container Docker su Linux cambiando solo Gateway e DNS."
entrance: open
order: 34
---

# VPN per tutta la casa: console, TV, iPhone

[English](home-gateway.md)

## Fa al caso mio?

**Cosa ti serve:**

- Un computer Linux sempre acceso e collegato al router con un **cavo Ethernet** (un Raspberry Pi con sistema a 64 bit, un mini computer o un NAS che esegue Docker con `macvlan`).
- Kernel Linux **4.11 o successivo**, `/dev/net/tun` e `nf_tables` (necessario per la modalità chiusa predefinita). Molti NAS più vecchi, inclusi diversi modelli Synology, perdono `/dev/net/tun` dopo il riavvio oppure usano il kernel 4.4 e non soddisfano questi requisiti. Controlla prima sul computer Linux:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  La versione del kernel deve essere `4.11` o superiore ed entrambi i percorsi devono esistere.
- Il Wi-Fi sul computer Linux non funziona per questa modalità (`macvlan` richiede una scheda cablata) e Docker su Windows e Mac non può assegnare a un container un indirizzo proprio nella rete di casa.

**Quando conviene un altro metodo:**

Se non hai un computer Linux sempre acceso e collegato via cavo, questa guida non fa per te. Xbox, Apple TV e la maggior parte delle TV Samsung o LG non hanno un campo proxy, quindi con un gateway il loro traffico passa dalla VPN senza modificare il router. Senza un server Linux ci sono altre opzioni:

- [Xbox](xbox.it.md): hotspot mobile di Windows, cavo Ethernet da un computer Windows o un router.
- [PlayStation](playstation.it.md) e [Nintendo Switch](nintendo-switch.it.md): proxy da un telefono Android o da un computer.
- [Android TV e Google TV](android-tv.it.md): installa Workbench VPN direttamente sulla TV.
- Samsung, LG e Apple TV: cavo HDMI, mirroring dell’intero schermo o router ([TV, console o router](tv-console-router.it.md)).

Avvii un solo container su quel computer Linux e sul dispositivo cambi solo **IP**, **Gateway** e **DNS**. Non si installa nulla sulla console o sulla TV e il router resta com’è.

> **Limiti chiari:** i server gratuiti appartengono a sconosciuti e i loro gestori vedono quali siti apre la casa (banche, servizi di pagamento, account venditore e servizi pubblici [del nostro elenco](../vpn/finance-domain-sources.md) passano direttamente, a meno che non attivi il mascheramento dell’indirizzo). I server gratuiti vanno bene per negozi, video e download, ma **non** per i giochi online con gli amici: sono lenti per giocare e spesso non fanno passare UDP. Per il gioco online o l’uso quotidiano in casa è meglio [un tuo server](i-have-a-key.it.md).

### Se puoi cambiare solo il DNS

Il DNS indica al dispositivo l’indirizzo di un sito. Il percorso lo decide il gateway. Anche se il DNS restituisce l’indirizzo del container, il nome del sito all’inizio della connessione (SNI) può essere nascosto. Un browser può richiedere più siti sulla stessa connessione verso un server condiviso. Il gateway non legge i nomi dentro le richieste cifrate e un’app con un proprio DNS può uscire direttamente.

Qui non esiste una modalità solo DNS. Se hai già cambiato il DNS, ripristina il valore precedente. Puoi [usare un router con un tuo server](home-router.it.md). Per app con campi proxy, nome utente e password, vedi [Home Assistant](home-assistant-vpn.it.md).

### Se usi Starlink

Serve una porta Ethernet sul router o un adattatore compatibile. Collega il computer via cavo. La TV deve poterlo raggiungere sulla stessa rete di casa. Una rete ospiti isolata può impedire alla TV di aprire la pagina di controllo. Usa gli indirizzi della tua rete come mostrato sotto e lascia il router in modalità normale. Non serve attivare Bypass né aprire porte verso internet.

## Configurazione

1. Scarica [compose.gateway.yml](../../compose.gateway.yml) in una cartella sul computer Linux collegato via cavo (Raspberry Pi, mini computer o NAS compatibile).
2. Crea accanto un file `.env` con la scheda di rete cablata, la sottorete domestica, l’indirizzo del router e un indirizzo libero per il container (scrivi i valori tra apici singoli):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Il comando `ip route` su questo computer mostra questi numeri. Nella riga `default via 192.168.1.1 dev eth0` il router è dopo `via` e la scheda dopo `dev`. `PW_NET_CARD` deve essere l’interfaccia Ethernet cablata collegata al router, non il Wi-Fi. Per il container scegli un indirizzo che nessuno usa, meglio verso la fine della sottorete.

   Hai una chiave o un abbonamento? Inseriscilo in `PW_VPN_KEY='...'` ed elimina `PW_VPN_STRANGERS`.
3. Avvia il container: `docker compose -f compose.gateway.yml up -d`.
4. Attendi finché `docker compose -f compose.gateway.yml ps` mostra `healthy`.
5. Stampa i numeri esatti e i passaggi per ogni dispositivo, insieme al paese e al ritardo del server in uso:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. Su PlayStation, Xbox, Switch, Apple TV, TV (Android TV, Google TV, Samsung o LG), iPhone, Android o Windows apri le impostazioni di rete, scegli IP e DNS **Manuale** (o **Statico**) e inserisci tutti e quattro i valori mostrati dal comando sopra: indirizzo IP del dispositivo, maschera di sottorete (o lunghezza del prefisso), gateway (router) e DNS. Su iPhone tocca prima **Salva** in **Configura IP**, poi apri **Configura DNS**, rimuovi le voci vecchie, aggiungi l’indirizzo DNS e tocca **Salva**.

## Passaggi per una TV

Le voci di menu cambiano leggermente secondo modello e anno. Inserisci i quattro numeri stampati dal comando `steps` (indirizzo IP del dispositivo, maschera di sottorete o lunghezza del prefisso, gateway e DNS). Sia **Gateway** sia **DNS** ricevono l’indirizzo del container.

- **Android TV / Google TV:** se la TV consente di installare file APK, installare [Workbench VPN direttamente sulla TV](android-tv.it.md) è più semplice e non richiede un computer Linux. Per usare invece il gateway di casa, apri **Impostazioni → Rete e Internet → la tua rete Wi-Fi o Ethernet → Impostazioni IP → Statico**. Inserisci IP del dispositivo, gateway, lunghezza prefisso (per esempio `24`) e DNS 1.
- **Samsung (Tizen):** apri **Impostazioni → Generali (o Connessione) → Rete → Stato rete → Impostazioni IP**. Imposta **Impostazione IP** su **Immettere manualmente** (e **Impostazione DNS** su **Immettere manualmente** se è separata), poi compila Indirizzo IP, Maschera di sottorete, Gateway e Server DNS.
- **LG (webOS):** apri **Impostazioni (icona ingranaggio) → Tutte le impostazioni → Generali → Rete** (su webOS più vecchi: **Tutte le impostazioni → Rete**). Scegli **Connessione cablata (Ethernet)** oppure **Connessione Wi-Fi → Altre impostazioni Wi-Fi → Impostazioni Wi-Fi avanzate → Modifica**. Disattiva **Imposta automaticamente**, compila Indirizzo IP, Subnet Mask, Gateway e Server DNS, poi scegli **Connetti**.
- **Roku:** qui il gateway non si può usare. La [configurazione di rete di Roku](https://support.roku.com/en-us/article/connect-to-wifi) chiede solo rete cablata o Wi-Fi, nome della rete e password, senza campi per gateway o DNS. Usa un router con un tuo server o un [hotspot Windows](tv-samsung-lg.it.md#through-a-windows-computer).

## La mia console passa davvero dalla VPN?

**Su un dispositivo con browser** (TV, telefono, computer) apri `http://` seguito dall’indirizzo del container, per esempio `http://192.168.1.250`. Dopo qualche secondo la pagina mostra uno di questi messaggi:

- *Questo dispositivo passa dalla VPN*, con paese e ritardo.
- *Questo dispositivo non passa dalla VPN*, e cosa inserire.
- *Nessun server funziona ora*, e se il dispositivo è bloccato o esce direttamente.

La pagina mostra soltanto informazioni. Non c’è nulla da premere e si apre solo ai dispositivi autorizzati a usare il container.

Il segno di spunta verde “VPN funzionante” appare quando il browser raggiunge la pagina interna del gateway sia tramite indirizzo sia tramite nome e il gateway è connesso alla VPN. Questo controlla la configurazione del browser, ma non verifica tutte le app né IPv6. Per condividere il risultato, ritaglia lo screenshot solo sul riquadro con il segno di spunta e i tre passaggi, così l’indirizzo del dispositivo resta fuori.

**Per una console senza browser** chiedi al container quale strada ha seguito ogni dispositivo negli ultimi dieci minuti:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

L’indirizzo della console si trova nelle sue impostazioni di rete. Apri lo store sulla console e ricontrolla: il tempo sotto **Through the VPN** deve essere recente. **Refused** può indicare anche una connessione senza cifratura: con i server gratuiti il container la blocca perché il gestore del server potrebbe leggerla. L’elenco resta nella memoria del container per dieci minuti e non memorizza siti.

## Regole diverse per dispositivi diversi

Tutte le impostazioni vanno nel file `.env`. Un dispositivo è indicato con il suo indirizzo; più indirizzi si separano con virgole. Assegna quindi al dispositivo un **indirizzo fisso**: inseriscilo a mano sul dispositivo oppure prenotalo nel router. Dopo ogni modifica esegui `docker compose -f compose.gateway.yml up -d`.

### La TV continua a funzionare se la VPN cade

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Finché un server funziona, la TV passa dalla VPN come tutti gli altri dispositivi. Quando nessun server funziona, esce direttamente mentre tutti gli altri restano bloccati. Il cambio richiede fino a circa un minuto e, appena torna un server, la TV ricomincia a usarlo. Mentre esce direttamente, i siti vedono il tuo indirizzo reale e ciò che è bloccato nella tua rete non si apre.

Un dispositivo presente anche in `PW_VPN_DEVICES` resta bloccato: quell’elenco significa “solo tramite VPN”. Se il container stesso è spento, nessun dispositivo che lo usa ha internet.

### Modalità bambini

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Per questi dispositivi il container rifiuta i siti per adulti: circa 48.000 nomi presi dall’[elenco pubblico di Steven Black](https://github.com/StevenBlack/hosts), con tutti i sottodomini. Scarica l’elenco tramite la VPN e lo aggiorna una volta alla settimana. Se l’aggiornamento fallisce, resta valido l’elenco precedente. Se manca del tutto, come al primo avvio, questi dispositivi restano **senza internet** finché l’elenco non viene scaricato.

**È un aiuto, non una garanzia.** Conosce solo i nomi in elenco, quindi un sito nuovo passa, come anche le immagini nei motori di ricerca, nei servizi di messaggistica e nei social network. Un ragazzo può aggirarlo con i dati mobili, un’altra VPN o un proxy sul dispositivo, un altro indirizzo o gateway nelle impostazioni di rete, l’IPv6 rimasto attivo sul router o un browser che nasconde i nomi dei siti. Il container non può nemmeno attivare il filtro famiglia di un servizio DNS per un singolo dispositivo, perché usa un solo DNS per tutti. Imposta anche il controllo genitori su telefono, console o TV.

### Meno pubblicità

```sh
PW_VPN_BLOCK_ADS='yes'
```

Per tutti i dispositivi il container blocca i nomi di pubblicità e tracker usando lo stesso elenco dell’opzione **Blocca pubblicità e tracker** nell’app per computer. È utile sulle TV, dove non si può installare un blocco pubblicità. La pubblicità servita dallo stesso indirizzo del video, come su YouTube, rimane. Se un’app smette di funzionare, rimuovi questa riga.

### Giochi

```sh
PW_VPN_UDP='yes'
```

Giochi e chiamate vocali richiedono UDP e molti server gratuiti non lo supportano. Con questa impostazione il container prova fino a otto server funzionanti dopo la connessione e mantiene quello che supporta UDP con il ritardo più basso. Ci vuole circa mezzo minuto e nel frattempo i download possono interrompersi. Non cambia server mentre qualcuno gioca. `devices` e `steps` mostrano il ritardo.

## Controlla IPv6

Il container gestisce solo IPv4. Se il router assegna IPv6, i dispositivi mantengono indirizzo IPv6 e DNS IPv6 del router, quindi parte del traffico esce direttamente saltando la VPN, anche quando nessun server VPN funziona.

- **Come accorgersene:** i dettagli di rete del dispositivo mostrano un indirizzo IPv6 o DNS IPv6 (indirizzi lunghi con i due punti `:`), un sito di verifica IP mostra il tuo indirizzo o paese reale invece di quello della VPN, oppure i siti si aprono anche se nessun server VPN risponde.
- **Come risolvere:** disattiva prima IPv6 nelle impostazioni del router (quasi nessuna TV, console o telefono ha un interruttore IPv6 proprio). Su Windows puoi disattivare anche **Protocollo Internet versione 6 (TCP/IPv6)** nelle proprietà della scheda di rete.

## Quando un server si ferma e come tornare indietro

Il container deve restare acceso per tutto il tempo in cui i dispositivi lo usano. Nella modalità chiusa predefinita, il blocco è attivo fin dal primo istante di avvio del container (a parte il primo secondo o due di avvio): finché nessun server VPN risponde, il traffico **IPv4** di quei dispositivi si ferma invece di uscire direttamente. Con IPv6 spento sul router o sul dispositivo, non esce nulla direttamente.

Per riportare un dispositivo a internet normale, rimetti IP e DNS su **Automatico** (su LG riattiva **Imposta automaticamente**).

Solo la TV deve continuare, o tutti? Vedi [la TV continua a funzionare se la VPN cade](#la-tv-continua-a-funzionare-se-la-vpn-cade). `PW_VPN_WHEN_DOWN='direct'` fa uscire direttamente tutti i dispositivi.

Tutte le impostazioni e come funziona dentro: [distribuzione Docker](../automation/docker.md#home-gateway).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
