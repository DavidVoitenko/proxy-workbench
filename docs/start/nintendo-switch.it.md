---
layout: guide
lang: it
title: "Nintendo Switch e Switch 2 tramite VPN"
description: "Inserisci l’indirizzo e la porta del telefono Android o del computer nelle impostazioni di rete della Switch."
entrance: open
order: 18
---

# Nintendo Switch e Switch 2 tramite VPN

[English](nintendo-switch.md)

Non puoi installare un’app VPN su Nintendo Switch o Switch 2, ma nelle impostazioni di rete puoi configurare un proxy manuale. Il proxy è l’indirizzo del telefono o del computer che invia il traffico web della console tramite la VPN.

**Cosa serve:** una Nintendo Switch o Switch 2 e un telefono Android o un computer connesso allo stesso Wi-Fi di casa o all’hotspot del telefono (oppure collegato allo stesso router via cavo). Una rete Wi-Fi ospiti separa i dispositivi e non funziona.

**Il pulsante che ti serve: Condividi la VPN** (Android)

## Con un telefono Android

1. Connetti **Workbench VPN** sul telefono tramite un server. La modalità diretta senza server non può essere condivisa. Ecco [come installare l’app](phone-android.it.md).
2. Nella schermata principale tocca **Condividi la VPN con una TV** (oppure apri **Altro → Condividi la VPN**) e tocca **Condividi**. Lascia aperta questa pagina: **Indirizzo** e **Porta** si trovano subito sotto i passaggi (di solito la porta è `8899`).
3. Collega la Switch o Switch 2 allo stesso Wi-Fi, all’hotspot del telefono o allo stesso router con un cavo LAN.
4. Apri le impostazioni del proxy ([guida Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): Menu HOME → Impostazioni di sistema → Internet → Impostazioni Internet. Per il Wi-Fi seleziona la tua rete in Reti registrate; su Switch 2 con cavo LAN tramite dock seleziona Connessione cablata in Reti salvate. Scegli Modifica impostazioni → Impostazioni proxy → Attiva.
5. Inserisci l’indirizzo del telefono in Server e la porta in Porta. Lascia Autenticazione automatica su No (lascia vuoti nome utente e password). Seleziona Salva, poi **OK**.
6. Connettiti alla rete o avvia il test della connessione. Sul telefono compare la richiesta di confermare che il dispositivo è tuo: tocca **Sì**. Esegui di nuovo il test della connessione sulla console.

**Come verificare che funzioni:** il test della connessione riesce, l’indirizzo della console appare in **Dispositivi autorizzati** sul telefono e Nintendo eShop o un video si apre nel paese della VPN.

## Con un computer

1. Apri Proxy Workbench sul computer e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router**, poi **TV e console**, **Console o TV con impostazione proxy** e **Mostra indirizzo e porta**. In quella pagina appaiono **Indirizzo** e **Porta** (di solito la porta è `8888`, `8080` o `3128`). Su una rete Wi-Fi pubblica senza password, l’app chiede prima conferma perché la rete è condivisa con altre persone.
3. Inserisci questo indirizzo e questa porta sulla Switch o Switch 2 in Impostazioni proxy, lascia Autenticazione automatica su No e seleziona Salva, poi **OK**.
4. Esegui il test della connessione sulla console. Premi **Sì, consenti** sul computer, poi ripeti il test della connessione.

**Come verificare che funzioni:** accanto all’indirizzo della console, il computer mostra **Funziona tramite questo computer.** e il test della connessione riesce.

Su Windows 11 24H2 o successivo puoi anche condividere direttamente la VPN tramite una rete Wi-Fi temporanea, senza impostare un proxy: avvia Proxy Workbench come amministratore, connettiti a un server con **Tutto il computer** e **Nascondi sempre il mio indirizzo**, premi **Condividi la VPN tramite Wi-Fi** sotto **TV e console**, collegati a quella rete dalla Switch o Switch 2 e imposta manualmente i DNS `1.1.1.1` e `1.0.0.1`. Così passa anche il traffico UDP (gioco online e chat vocale) e internet diretto resta bloccato se la VPN cade. Per interrompere, premi **Disattiva la condivisione Wi-Fi e ripristina le impostazioni**.

## Cosa passa e come tornare indietro

- Nintendo eShop, aggiornamenti, download e video passano dalla VPN (solo TCP).
- Il gioco online usa soprattutto UDP e aggira il proxy. Per giocare online serve un router con [un tuo server](i-have-a-key.it.md) oppure la rete Wi-Fi temporanea su Windows 11 24H2+ (descritta sopra). Vedi [una TV, una console o un router](tv-console-router.it.md).
- Sul telefono Android, l’autorizzazione dura solo per questa sessione. Se la VPN o il Wi-Fi si interrompono, la condivisione si arresta automaticamente. Tocca **Disconnetti** accanto al dispositivo o **Interrompi** per terminarla.
- Sul computer, l’accesso resta salvato sulla stessa rete domestica dopo il riavvio (fino a 8 dispositivi alla volta). Usa **Rimuovi** accanto al dispositivo o **Disattiva per tutti** per terminarlo.
- Quando la condivisione si interrompe o il computer è spento, la console non ha internet. Reimposta Impostazioni proxy su Disattivato e seleziona Salva.

## Se non ha funzionato

- **Il telefono o il computer non chiede nulla.** La console deve essere sulla stessa rete domestica, non sul Wi-Fi ospiti. Consenti le connessioni in ingresso se il firewall del computer lo chiede.
- **Funzionava, poi ha smesso.** Il router potrebbe aver assegnato un nuovo indirizzo al telefono o al computer, oppure la condivisione dal telefono potrebbe essersi interrotta. Controlla di nuovo lo schermo e inserisci l’indirizzo e la porta attuali.
- **eShop si apre, il gioco online no.** Il traffico dei giochi usa UDP e aggira il proxy. Per giocare online serve un router con un tuo server.
- **Internet non funziona dopo aver interrotto la condivisione.** Reimposta Impostazioni proxy su Disattivato sulla Switch o Switch 2 e salva.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
