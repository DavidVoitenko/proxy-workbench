---
layout: guide
lang: it
title: "Connetti un iPhone: tre modi"
description: "Usa sing-box, collegati al tuo server IKEv2 o configura il Wi-Fi di casa con un solo profilo."
entrance: open
order: 3
---

# Connetti un iPhone: tre modi

[English](phone-iphone.md)

In Proxy Workbench apri **Telefono e altri dispositivi → iPhone e Apple TV** per configurare un iPhone o un iPad. Per sing-box ti basta l’accesso a internet. Per trasferire un profilo privato, collega entrambi i dispositivi alla stessa rete di casa. Non serve un abbonamento Apple Developer a pagamento.

Non hai un computer? [Configura una VPN gratuita su iPhone senza computer](iphone-without-computer.it.md). Non sai quale metodo fa per te? [Rispondi a tre brevi domande](iphone.it.md).

**Prima, sul computer:** apri Proxy Workbench, scegli **Internet**, premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router** e **iPhone e Apple TV**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Cosa serve | Funziona fuori casa |
| --- | --- | --- |
| [sing-box](#1-con-server-gratuiti) | Un’app gratuita | Sì, l’elenco si aggiorna tramite internet |
| [VPN integrata](iphone-built-in-vpn.it.md) | Il tuo server IKEv2 | Sì |
| [Wi-Fi di casa](#2-senza-app-con-questa-rete-wi-fi) | Un computer sempre acceso | No |
| [Con il mio proxy](#3-con-il-mio-proxy) | Un proxy che hai comprato | Sì |

## 1. Con server gratuiti

Scegli sing-box. Installa l’[app gratuita](https://apps.apple.com/app/sing-box-mt/id6785326793), aprila, tocca **Install Network Extension**, poi **Consenti**, e inserisci il codice dell’iPhone. Poi scegli **Nuovo profilo** → **Scansiona codice QR**, inquadra il codice sul computer e tocca **Crea**. L’aggiornamento automatico è già attivo. Tocca ▶︎ per avviare la VPN. Anche la fotocamera dell’iPhone può leggere questo codice. Se lo scanner non è disponibile, [aggiungi il profilo dal telefono](iphone-auto-switch.it.md). Il [profilo cambia server automaticamente](iphone-auto-switch.it.md) e si aggiorna anche lontano dal computer.

Su un Mac con macOS 13 o successivo, installa [sing-box per macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Premi **Copia link** in Proxy Workbench. Crea un profilo di tipo «Remote» in sing-box, incolla il link, salva e attiva la VPN. Puoi trasferire il profilo su [Apple TV](apple-tv.it.md) da un iPhone o un iPad.

Se hai [il tuo server IKEv2](iphone-built-in-vpn.it.md), scegli **VPN integrata**. Una volta installato il profilo, puoi collegarti senza computer né app aggiuntive. [Imposta l’avvio rapido con Comandi Rapidi](iphone-auto-vpn.it.md).

### Un elenco da questo computer per un’altra app

1. Sul computer scegli **Con server gratuiti** e premi **Trova server e mostra il codice**. Il computer cerca e controlla i server gratuiti, poi mostra un codice.
2. Inquadra il codice con la fotocamera dell’iPhone e apri la pagina. Safari avvisa che la connessione non è privata. È normale: la pagina è sul tuo computer. Tocca **Mostra dettagli**, poi **visita questo sito web**.
3. La pagina compila i campi da sola. Se ti chiede un codice, inserisci quello mostrato dal computer e tocca **Ricevi**.
4. Tocca **Installa** accanto al nome dell’app e scaricala dall’App Store.
5. Torna alla pagina e tocca **Aggiungi a** accanto allo stesso nome.
6. Nell’app attiva la connessione. L’iPhone ti chiede di configurare la VPN: tocca **Consenti**.
7. Apri il sito che prima non si apriva.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Il computer mostra un codice per l’iPhone" width="440">

L’elenco sul telefono si aggiorna da solo mentre il computer è acceso e i due dispositivi sono sulla stessa rete Wi-Fi. Fuori casa resta l’ultimo elenco e i server gratuiti smettono presto di funzionare.

Questi server sono gestiti da sconosciuti, che vedono quali siti apri. Non inserire password e non aprire la banca tramite loro.

## 2. Senza app, con questa rete Wi-Fi

### Installa un solo profilo

1. Collega il computer tramite un server per tutti i siti. Usa questo metodo solo sulla tua rete. Collega l’iPhone o l’iPad alla stessa rete Wi-Fi di casa. Scegli **Wi-Fi di casa** nella finestra.
2. Inserisci il nome esatto della rete e la password WPA2 o WPA3. Premi **Mostra codice QR**. Il profilo include la password. Proxy Workbench non la salva sul computer.
3. Usa la fotocamera per aprire il codice in Safari. Non mostrare il codice ad altri, perché dà accesso alla password. Il link consente un solo download entro cinque minuti. Se Safari mostra un avviso sul certificato, confronta l’indirizzo e l’impronta SHA-256 con quelli sullo schermo del computer. Annulla se sono diversi o se non riesci a controllarli.
4. Consenti il download. Entro otto minuti vai in Impostazioni → Profilo scaricato, controlla il nome della rete e tocca Installa. Nelle impostazioni Wi-Fi controlla che Configura proxy sia su Automatico. Apri un sito in Safari. Per vedere l’elenco dei dispositivi sul computer, chiudi e riapri **Telefono e altri dispositivi**.

Quando il computer è spento, di solito i siti in Safari restano in attesa o mostrano un errore. Puoi selezionare la casella per consentire la connessione diretta se il proxy non funziona. In quel caso i siti vedono il tuo indirizzo. Questa autorizzazione resta sul dispositivo anche se in seguito cambi la protezione sul computer. Per revocarla, installa un nuovo profilo con la casella deselezionata. Le app che ignorano il proxy di sistema continuano comunque a collegarsi direttamente. Per quelle app usa la VPN.

Premi **Annulla il download** per disattivare il link prima del download. Per rimuovere la configurazione dopo l’installazione, elimina il profilo in Impostazioni → Generali → VPN e gestione dispositivi. Potrebbe essere necessario riconnettersi al Wi-Fi. **Smetti di condividere con tutti i dispositivi** sul computer interrompe la condivisione, ma lascia installato il profilo sul dispositivo. Se il computer o il telefono cambia indirizzo, crea un nuovo codice.

### Configura manualmente con accesso diretto in caso di errore

1. Sul computer premi **Connetti** e aspetta di vedere **Sei connesso**.
2. Scegli **Senza app, con questo Wi-Fi**. Vedrai un codice.
3. Scansionalo con l’iPhone e tocca **Copia l’indirizzo** nella pagina.
4. Sull’iPhone apri **Impostazioni → Wi-Fi** e tocca la «i» accanto alla tua rete.
5. In fondo, apri **Configura proxy**, scegli **Automatico**, incolla l’indirizzo in **URL** e tocca **Salva**.
6. Torna alla pagina e tocca **Controlla**.

Funziona con Safari e la maggior parte delle app. Chiamate, giochi, posta e alcune app di messaggistica passano fuori dal computer. Telegram ha un pulsante apposito nella stessa pagina. Funziona finché non disattivi la condivisione sul computer, su un massimo di otto dispositivi alla volta: per il telefono successivo, premi **Un altro telefono**. Se il computer è spento o resta senza connessione per circa un minuto e mezzo, l’iPhone non te lo segnala: si collega direttamente a internet e i siti vedono il tuo vero indirizzo. Quando la connessione torna, lo stesso indirizzo funziona di nuovo. Ti servono un nuovo codice e un nuovo indirizzo solo se il router ne ha assegnato un altro al computer.

**Quando hai finito,** scegli **Spento** nella stessa schermata. Altrimenti, quando il computer è spento, i siti si aprono lentamente, non si aprono affatto oppure si aprono direttamente e vedono il tuo vero indirizzo.

## 3. Con il mio proxy

1. Sul computer [aggiungi il proxy](own-proxy.it.md) e connettiti.
2. Premi **Tutti i metodi e le impostazioni**, poi **Connetti un telefono, una TV, una console o un router**, **iPhone e Apple TV** e **Con il mio server**. Vedrai un codice.
3. Sull’iPhone segui i passaggi dal 2 al 7 dell’elenco da questo computer.

Da quel momento il telefono funziona senza il computer. Il codice dà accesso al tuo proxy: non mostrarlo a sconosciuti. Anche un link del [tuo server](i-have-a-key.it.md) si trasferisce al telefono allo stesso modo.

## Se non ha funzionato

- **La pagina non si apre sul telefono.** Controlla che sia sulla stessa rete Wi-Fi. Spesso una rete per gli ospiti separa i dispositivi.
- **Nell’App Store non trovi l’app.** La selezione dipende dal paese del tuo account. Sul computer premi **Scegli un’altra app**.
- **L’app chiede subito di pagare.** Confronta il nome dello sviluppatore con quello sulla pagina: esistono app simili. Anche alcune app affidabili sono a pagamento, quindi puoi sceglierne un’altra.
- **Il telefono è connesso, ma i siti non si aprono.** Mostra di nuovo il codice e trasferisci un elenco aggiornato, oppure prova il secondo metodo.
- **Il tuo proxy non è compatibile.** Il computer te lo dice e spiega il motivo. Premi **Scegli un’altra app**.
- **Non hai un computer.** Segui la [guida per configurare una VPN gratuita senza computer](iphone-without-computer.it.md). Per il terzo metodo con il tuo proxy basta una sola volta il computer di qualcuno vicino a te.

Queste app sono create da altre persone e il progetto non può controllarle.

Vedi anche: [DNS cifrato in un solo file e proxy Wi-Fi](iphone-dns-proxy.it.md) · [cinque app gratuite senza computer](iphone-apps.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
