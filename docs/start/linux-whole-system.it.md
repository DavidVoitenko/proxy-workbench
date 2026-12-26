---
layout: guide
lang: it
title: "Fai passare tutto Linux da un solo indirizzo"
description: "Instrada l’intero sistema Linux attraverso un unico proxy o indirizzo server con prova temporanea e verifica."
entrance: expert
order: 36
---

# Fai passare tutto Linux da un solo indirizzo

[English](linux-whole-system.md)

Le impostazioni proxy del browser lasciano andare direttamente gli strumenti da terminale, i servizi in background e molte app Linux. Puoi instradare l’intera macchina Linux da un solo indirizzo con un comando pronto e una verifica.

La protezione completa (`--device --kill-switch`) gira come root e richiede il kernel Linux 5.12 o successivo (più `systemd` per l’avvio automatico). Ogni utente conserva chiavi separate, quindi lascia `sudo` in ogni passaggio.

1. Installa il componente Mihomo per root: `sudo proxy-workbench unblock install`.
2. Salva il tuo indirizzo (un proxy come `socks5://user:pass@host:port`, `http://...`, oppure un link server come `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, incolla la riga e premi Ctrl+D. Per un semplice proxy `host:port` senza schema, aggiungi `--kind socks5` oppure `--kind http`.
3. Inizia prima con una prova di cinque minuti, così tutto torna indietro da solo se perdi l’accesso:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Con SSH l’app trova e lascia raggiungibile la porta SSH. Se non riesce a rilevare la porta, aggiungi `--open-port 22`. Dopo la verifica togli `--try-minutes 5` (oppure sostituisci `--own` con `--auto --agree` per i server pubblici).
4. In un secondo terminale controlla lo stato e l’indirizzo di uscita visibile:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Disconnetti con `Ctrl+C` o `sudo proxy-workbench unblock down`. Per l’avvio automatico insieme a Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Su un desktop Linux con interfaccia grafica, attiva invece **Internet → Tutti i metodi e le impostazioni → Tutto il computer** (serve `polkit`/`pkexec`; vedi [Scegli cosa passa dalla VPN](whole-computer.it.md)).

## Se non ha funzionato

- **È attiva un’altra VPN (WireGuard, Tailscale).** `--device` rifiuta per non interrompere quel tunnel; disattivala prima oppure accedi con SSH diretto.
- **Root segnala che non ci sono chiavi.** Eseguire `add` senza `sudo` ha salvato le chiavi nel tuo utente normale; esegui `sudo proxy-workbench unblock add`.
- **Una porta di un servizio in ingresso deve restare aperta.** Aggiungi `--open-port PORT` (TCP sull’host stesso; i container Docker restano bloccati dal kill switch).
- **Maggiori dettagli.** Vedi [A Linux server without a screen](../vpn/linux-server.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
