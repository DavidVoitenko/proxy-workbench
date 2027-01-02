---
layout: guide
lang: it
title: "Home Assistant come proxy VPN"
description: "Crea un’app locale per Home Assistant e collega un dispositivo con impostazioni proxy HTTP o SOCKS5 al tuo server VLESS."
entrance: open
order: 34.2
---

# Home Assistant come proxy VPN

[English](home-assistant-vpn.md)

Usa questo metodo su Home Assistant OS con Supervisor su un computer a 64 bit Intel, AMD o ARM. Il dispositivo o l’app deve avere i campi per proxy, nome utente e password. Solo le richieste inviate al proxy passano da qui. Le altre app, il DNS e il traffico UDP possono continuare a uscire direttamente. Se la TV ha solo i campi gateway e DNS, usa il [gateway Linux cablato](home-gateway.it.md).

Questa app locale usa la stessa immagine container del gateway. Supervisor le assegna una rete interna e lascia intatte le rotte e il DNS di Home Assistant. Il [pannello di monitoraggio](../automation/home-assistant.md) è un’app separata.

## Installazione locale

1. Su un computer con Proxy Workbench installato, esegui questo comando in una cartella in cui puoi scrivere. Scegli un nome per la nuova cartella.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Copia l’intera cartella, compresi `.dockerignore` e `translations`, in `/local_apps/pw_home` (in precedenza `/addons/pw_home`) su Home Assistant, ad esempio tramite la condivisione locale Samba. Non mettere chiavi in questa cartella.
3. Apri **Impostazioni → App → Store delle app** (in precedenza **Componenti aggiuntivi**). Controlla gli aggiornamenti nel menu, trova **Proxy Workbench Home** tra le app locali e seleziona **Installa**. La compilazione richiede l’immagine pubblicata per la tua versione. Consulta le [istruzioni di Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Apri **Configurazione**. In `server` incolla un singolo link personale VLESS con TLS o Reality. Imposta `password` con una nuova password casuale da 12 a 255 caratteri ASCII stampabili senza spazi. Proteggi l’accesso alle impostazioni e ai backup, perché contengono entrambe le credenziali (link e password).
5. Solo su una rete domestica fidata, imposta la porta host di `7890/tcp` su `7890` se è libera. Imposta `enabled` su true, salva e premi **Avvia**. L’app si avvia manualmente. A ogni avvio scarica il componente VPN in una nuova cartella temporanea.

## Collega un’app e verifica

Nel client scegli il proxy HTTP o SOCKS5. Usa l’indirizzo locale di Home Assistant, la porta scelta, il nome utente `workbench` e la nuova password. Con SOCKS5 attiva il DNS remoto se disponibile. La password viaggia nella rete locale senza cifratura. Tieni la porta chiusa verso internet e disattiva nel client il passaggio automatico alla connessione diretta.

[Controlla l’indirizzo](check-connection.it.md) in quell’app. Ferma l’app di Home Assistant e apri una pagina nuova. Se si carica, controlla se il client passa alla connessione diretta.

## Annullare

Ripristina le precedenti impostazioni proxy del client. Ferma l’app, disattiva `enabled`, svuota il campo della porta host e salva. Se non ti serve più, rimuovi il link e la password o disinstalla l’app.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
