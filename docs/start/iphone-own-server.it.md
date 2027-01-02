---
layout: guide
lang: it
title: "Un server IKEv2 personale per i dispositivi Apple"
description: "Configura strongSwan IKEv2 sul tuo server Linux e installa un profilo VPN .mobileconfig pronto all’uso senza app aggiuntive."
entrance: open
order: 14.95
---

# Un server IKEv2 personale per i dispositivi Apple

[English](iphone-own-server.md)

Vuoi una VPN su iPhone, iPad, Mac o Apple TV usando solo la sezione integrata **Impostazioni → VPN** di Apple, senza installare alcuna app dall’App Store. Un solo comando configura strongSwan IKEv2 dai pacchetti di sistema sul tuo server Debian o Ubuntu e crea un profilo `.mobileconfig`.

- **Cosa ti serve:** un server Linux economico (Debian o Ubuntu con systemd), accesso tramite chiave SSH e porte UDP 500 e 4500 aperte nel pannello di hosting. Se vuoi un certificato Let’s Encrypt, punta anche un nome di dominio al server e apri la porta TCP 80.
- **Due scelte per il certificato:** `--cert ca` crea una tua autorità di certificazione sul computer (la chiave privata non lascia mai il computer) e funziona con un semplice indirizzo IP o con un dominio. `--cert letsencrypt --domain vpn.example.org` ottiene un certificato pubblico Let’s Encrypt e configura il rinnovo automatico.
- **Limite importante:** IKEv2 non maschera il traffico. Sulle reti che bloccano i protocolli VPN (UDP 500/4500) potrebbe restare fermo su connessione in corso o cadere. In quel caso usa un server mascherato: vedi [Il tuo iPhone: il metodo giusto per te](iphone.it.md) e [VPN integrata di iPhone](iphone-built-in-vpn.it.md).

## 1. Controlla l’anteprima e installa il server

Per prima cosa controlla la chiave del server e confronta la sua impronta con quella nel pannello di hosting:

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Controlla in anteprima tutte le modifiche senza toccare il server:

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

Installa strongSwan e salva il primo profilo `.mobileconfig` (chiede conferma prima di modificare qualcosa):

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Per Let’s Encrypt aggiungi `--cert letsencrypt --domain vpn.example.org`.

Ogni profilo fa passare tutto il traffico dalla tua VPN (`IncludeAllNetworks`, lasciando raggiungibili i dispositivi della rete di casa) e si attiva automaticamente su richiesta. Aggiungi `--except-wifi "Home"` per escludere la rete Wi-Fi di casa, oppure `--no-always` per connetterti solo a mano.

## 2. Installa il profilo sui dispositivi Apple

Per inviare il profilo tramite la rete Wi-Fi di casa come codice QR, esegui:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone e iPad:** apri il link in **Safari** (gli altri browser salvano soltanto il file), tocca **Consenti**, poi entro 8 minuti apri **Impostazioni → Profilo scaricato → Installa**. Attiva la VPN in **Impostazioni → VPN**.
- **Mac:** apri il file `.mobileconfig`, poi vai su **Impostazioni di Sistema → Generali → Gestione dispositivi** e installalo. Attiva la VPN in **Impostazioni di Sistema → Rete → VPN**.
- **Apple TV:** tvOS non ha un browser per scaricare direttamente i profili. Installa il file `.mobileconfig` con Apple Configurator o tramite un indirizzo di profilo MDM, poi attiva la VPN in **Impostazioni → Generali → Rete → VPN**.

## 3. Aggiungere o revocare un dispositivo

Ogni dispositivo riceve nome utente e password propri, così perdere un telefono non influisce sugli altri:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

La revoca aggiorna il server e disconnette subito solo la sessione attiva di quel dispositivo.

## 4. Controllare o rimuovere tutto

Controlla che strongSwan sia in funzione e in ascolto su UDP 500 e 4500:

```sh
proxy-workbench unblock ikev2 status
```

Rimuovi configurazione, regole firewall e NAT, ripristina l’inoltro e disinstalla solo i pacchetti aggiunti da questo comando:

```sh
proxy-workbench unblock ikev2 remove
```

Su ogni dispositivo Apple apri **Impostazioni → Generali → VPN e gestione dispositivo** e tocca **Rimuovi profilo**.

## Se non ha funzionato

- **La VPN resta su connessione in corso.** Verifica che le porte UDP 500 e 4500 siano aperte nel pannello di hosting. Se la rete filtra IKEv2, passa a un protocollo mascherato in [Il tuo iPhone: il metodo giusto per te](iphone.it.md).
- **Let’s Encrypt non riesce.** Assicurati che il dominio punti all’indirizzo IP del server e che la porta TCP 80 sia libera e aperta. Altrimenti usa `--cert ca`.
- **Il profilo scaricato è sparito.** Aprilo in **Safari** e installalo entro 8 minuti in **Impostazioni → Profilo scaricato**.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
