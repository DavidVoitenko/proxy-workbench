---
layout: guide
lang: it
title: "Come disattivare o rimuovere qualsiasi VPN"
description: "Disattiva o elimina una VPN su iPhone, Android, Windows o Mac e ripristina la connessione se non c’è più internet."
entrance: both
order: 6
---

# Come disattivare o rimuovere qualsiasi VPN

[English](turn-off-vpn.md)

Disattivare una VPN la lascia sul dispositivo. Rimuoverla la elimina. In entrambi i casi un abbonamento a pagamento continua: vedi [come annullarlo](cancel-vpn-subscription.it.md). Il dispositivo è del lavoro o della scuola? Chiedi prima a chi lo gestisce.

## iPhone e iPad

1. Apri **Impostazioni → Generali → VPN e gestione dispositivi**.
2. Per disattivare una VPN, disconnettila da lì.
3. Per rimuoverla, tocca la “i” accanto, poi **Elimina VPN** e conferma ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Elimina anche l’app della VPN: tieni premuta la sua icona, scegli **Rimuovi app** ed eliminala ([Apple](https://support.apple.com/en-us/101550)).

## La VPN sull’iPhone si attiva da sola

- **Connetti su richiesta.** Tocca la “i” accanto alla VPN. Se vedi **Connetti su richiesta**, disattivala.
- **L’app.** Un’app VPN potrebbe aggiungerla di nuovo. Disattiva la connessione automatica al suo interno oppure elimina l’app.
- **Un profilo.** In **Impostazioni → Generali → VPN e gestione dispositivi**, tocca il profilo che non vuoi, poi **Elimina profilo** e riavvia l’iPhone. Vengono rimosse anche le impostazioni e le app installate con il profilo ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Apri **Impostazioni → Rete e internet → VPN**. I nomi cambiano tra un telefono e l’altro: se non la trovi, cerca “VPN” nelle impostazioni.
2. Tocca l’ingranaggio accanto alla VPN. Disattiva la VPN. L’opzione **VPN sempre attiva** è attiva? Disattiva anche quella.
3. Per rimuoverla, tocca **Dimentica** ([Google](https://support.google.com/android/answer/9089766)).
4. È stata installata con un’app? In **Google Play**, tocca la tua foto profilo, **Gestisci app e dispositivo**, **Gestisci**, scegli l’app e tocca **Disinstalla** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Per disattivarla, seleziona l’icona di rete sulla barra delle applicazioni e disattiva la VPN. Le stesse VPN si trovano in **Impostazioni → Rete e internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Una VPN con un proprio programma: apri **Impostazioni → App → App installate**, trovala, premi i tre puntini e scegli **Disinstalla** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Una connessione aggiunta a mano in Windows si può rimuovere in PowerShell: `Get-VpnConnection` mostra i nomi, `Remove-VpnConnection -Name "the name"` ne rimuove una ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Apri **Impostazioni di Sistema** e fai clic su **VPN** a sinistra. Disattiva l’interruttore.
2. Per rimuoverla, fai clic sulla “i” accanto, poi **Rimuovi configurazione** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connetti su richiesta** si trova nella stessa pagina: disattivala se la VPN si riattiva.
3. Un profilo: **Impostazioni di Sistema → Generali → Gestione dispositivi**, sceglilo e rimuovilo ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. L’app: avvia il suo programma di disinstallazione se ne ha uno, altrimenti trascinala da **Applicazioni** nel Cestino ([Apple](https://support.apple.com/en-us/102610)).

## Nessun accesso a internet dopo una VPN

Una VPN può lasciare un proxy o un’impostazione DNS. Riavvia prima il computer, poi controlla qui. Su un computer di lavoro queste impostazioni potrebbero esserci apposta.

- **Windows, proxy.** **Impostazioni → Rete e internet → Proxy**: premi **Configura** accanto a **Usa un server proxy**, disattivalo e premi **Salva**. Fai lo stesso per **Usa script di configurazione** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Impostazioni → Rete e internet → Wi-Fi** o **Ethernet**, apri la tua rete, premi **Modifica** accanto a **Assegnazione IP**, scegli **Automatico (DHCP)** e premi **Salva** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Prima annota i vecchi valori.
- **Mac, proxy.** **Impostazioni di Sistema → Rete**, la tua connessione, **Dettagli → Proxy**: disattiva i proxy che non hai impostato tu, poi premi **OK**.
- **Mac, DNS.** Sempre in **Dettagli**, poi **DNS**: seleziona un server che non hai aggiunto tu e premi il pulsante meno ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Se la VPN era Proxy Workbench

- **Disconnetti** ripristina le impostazioni di rete modificate dall’app.
- Dopo un arresto anomalo, riavvia l’app. Se dice che le impostazioni non sono state ripristinate, premi **Dettagli**, poi **Ripristina le impostazioni**.
- Avevi attivato il DNS cifrato per tutto il computer? Premi **Ripristina le impostazioni precedenti**.
- Per togliere tutto, segui [Rimuovi l’app](remove-the-app.it.md).

L’app ripristina solo le proprie modifiche. Ciò che ha lasciato un’altra VPN va tolto a mano come indicato sopra.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
