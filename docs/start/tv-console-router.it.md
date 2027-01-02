---
layout: guide
lang: it
title: "TV, console o router"
description: "Porta la VPN su una TV, una PlayStation, una Switch, una Xbox, un’Apple TV o in tutta casa."
entrance: open
order: 16
---

# TV, console o router

[English](tv-console-router.md)

Non sempre puoi installare una VPN su una console o una TV. Un proxy è un indirizzo del telefono o del computer che fa passare il traffico web attraverso la VPN. Può aiutarti il computer, il telefono Android o il router. Trova il tuo dispositivo.

| Dispositivo | Cosa serve | Il computer deve restare acceso? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.it.md), [Nintendo Switch e Switch 2](nintendo-switch.it.md), una TV con impostazione proxy | Un indirizzo e una porta dal telefono Android o dal computer | Sì (o un telefono) |
| [Un telefono Android precedente alla versione 8](#old-phone) | Un indirizzo e una porta del computer | Sì |
| [Android TV, Google TV, box, Fire TV](android-tv.it.md) | La nostra app direttamente sulla TV | No |
| [Xbox (Series X, Series S, One)](xbox.it.md) | Una rete Wi-Fi temporanea con un clic su Windows 11 24H2+, un hotspot Windows o un cavo Ethernet, un router o un [gateway Linux cablato](home-gateway.it.md) | Sì, oppure un router / Linux |
| [Apple TV (tvOS)](apple-tv.it.md) | Un’app gratuita dell’App Store (tvOS 17+), un [gateway Linux cablato](home-gateway.it.md), un router, il mirroring AirPlay o un cavo HDMI | No (app/router) / Linux |
| [TV senza Android (Samsung, LG)](tv-samsung-lg.it.md) | Un cavo HDMI, il mirroring dell’intero schermo, un router o un [gateway Linux cablato](home-gateway.it.md) (un proxy solo su rari modelli) | Sì, oppure un router / Linux |
| Tutti i dispositivi di casa | Un router e un tuo server, oppure un [gateway Linux cablato](home-gateway.it.md) | No (router) / Linux |

Guide brevi per dispositivo: [PlayStation](playstation.it.md) · [Nintendo Switch](nintendo-switch.it.md) · [Xbox](xbox.it.md) · [Apple TV](apple-tv.it.md) · [Android TV, Fire TV, Apple TV, Samsung e LG](android-tv.it.md) · [VPN per tutta la casa](home-gateway.it.md) · [Quale metodo va bene per la mia TV](tv-brands.it.md) · [Fire TV Stick](fire-tv.it.md) · [Samsung e LG](tv-samsung-lg.it.md).

## PlayStation, Nintendo Switch o TV con impostazione proxy (da un computer)

1. Apri Proxy Workbench e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router**, poi **TV e console** e **Console o TV con impostazione proxy**.
3. Premi **Mostra indirizzo e porta**. In quella pagina compaiono **Indirizzo** e **Porta** (di solito `8888`, `8080` o `3128`). Su una rete Wi-Fi pubblica senza password, l’app chiede prima il permesso perché la rete è condivisa con estranei.
4. Sulla console o sulla TV apri le impostazioni di rete, scegli la rete di casa, attiva il server proxy e inserisci questo indirizzo e questa porta. Lascia vuoti il nome utente e la password.
5. Avvia il controllo della connessione sulla console. La prima volta potrebbe non riuscire. Il computer chiede se il dispositivo è tuo: premi **Sì, consenti**.
6. Avvia di nuovo il controllo sulla console.

Accanto al dispositivo, il computer mostra **Funziona tramite questo computer.** Puoi usarlo con un massimo di 8 dispositivi alla volta. Sulla stessa rete di casa, l’accesso resta salvato anche dopo un riavvio. Per interromperlo, usa **Rimuovi** accanto a un dispositivo oppure **Disattiva per tutti**. I dispositivi possono raggiungere solo internet, non il computer stesso né il resto della rete di casa.

Lo store, i video e i download passano quindi dal computer. I giochi online di solito non passano dal proxy: per usarli serve un router. Quando il computer è spento, disattiva il proxy anche sulla console, altrimenti non avrà internet.

<a id="old-phone"></a>

## Un telefono Android precedente alla versione 8

1. Segui i passaggi da 1 a 3 qui sopra sul computer per ottenere **Indirizzo** e **Porta**.
2. Sul telefono apri **Impostazioni → Wi-Fi** (oppure **Rete e internet → Wi-Fi**). Tieni premuta la rete Wi-Fi di casa, oppure tocca l’icona delle impostazioni, e scegli **Modifica rete**.
3. Apri **Opzioni avanzate**, imposta **Proxy** su **Manuale**, inserisci **Indirizzo** e **Porta** mostrati dal computer e tocca **Salva**.
4. Apri una pagina nel browser del telefono. La prima volta potrebbe non caricarsi. Sul computer premi **Sì, consenti**, poi ricarica la pagina sul telefono.

Alcune app ignorano il proxy Wi-Fi e non passano dal computer. Quando il computer è spento o esci di casa, rimetti **Proxy** su **Nessuno** nelle stesse impostazioni Wi-Fi, altrimenti il telefono non avrà internet su quella rete.

## Da un telefono Android

Su una Android TV, Google TV o un box TV, installa Workbench VPN direttamente sulla TV. Per una PlayStation, una Switch, un’altra TV con menu proxy o un tablet connessi alla stessa rete Wi-Fi o all’hotspot del telefono, il telefono può condividere la propria VPN ([perché un normale hotspot salta la VPN](android-hotspot-vpn.it.md)):

1. Connetti Workbench VPN sul telefono tramite un server. La modalità di bypass diretto non può essere condivisa.
2. Nella schermata principale tocca **Condividi la VPN con una TV** (oppure apri **Altro → Condividi la VPN**) e tocca **Condividi**. Nella pagina compaiono **Indirizzo** e **Porta** (di solito la porta `8899`).
3. Sulla TV, console o tablet apri le impostazioni di rete, connettiti alla stessa rete Wi-Fi o all’hotspot, scegli un proxy manuale e inserisci quell’indirizzo e quella porta. Lascia vuoti nome utente e password.
4. Quando il dispositivo si connette, il telefono chiede se è tuo. Tocca **Sì**. Il dispositivo compare in **Dispositivi autorizzati** e resta autorizzato solo per questa sessione.

Con un’impostazione proxy su TV o console, lo store, i video e i download passano dal telefono (solo TCP), mentre i giochi online e le app che ignorano il proxy del dispositivo non passano dal proxy. La condivisione si interrompe automaticamente se cade la VPN o il Wi-Fi. Puoi toccare **Disconnetti** accanto a qualsiasi dispositivo autorizzato o **Interrompi** in qualsiasi momento. Poi disattiva il proxy sulla TV o sulla console per ripristinare l’accesso a internet.

## Condividere la VPN con qualsiasi dispositivo tramite codice QR

1. Sul telefono Android connesso alla VPN tramite un server, apri **Condividi la VPN** e attiva la condivisione. Il telefono mostra un codice QR e l’indirizzo e la porta locali.
2. Sull’altro dispositivo, connettiti alla stessa rete Wi-Fi o all’hotspot del telefono.
3. Su un telefono o un tablet, inquadra il codice con la fotocamera. Si apre una pagina con i passaggi per questo dispositivo e pulsanti che copiano l’indirizzo e la porta. Un computer, una TV o una console non hanno una fotocamera: inserisci l’indirizzo e la porta mostrati sullo schermo del telefono.
   - **iPhone e iPad:** segui i passaggi **Impostazioni → Wi-Fi → i → Configura proxy → Automatico** usando l’indirizzo `/proxy.pac` mostrato nella pagina, oppure imposta un proxy manuale.
   - **Un altro telefono Android:** se serve, scarica Workbench VPN direttamente dal primo telefono, poi tocca **Connettiti tramite questo telefono** per aggiungerlo come server e connetterti. Quando il server attivo supporta UDP, anche chiamate e giochi online passano dal primo telefono. Sono indicati anche i passaggi per impostare manualmente il proxy Wi-Fi.
   - **Windows, macOS e Linux:** inserisci l’indirizzo dello script di configurazione automatica (`/proxy.pac`) nelle impostazioni proxy del sistema, oppure imposta un proxy manuale.
   - **ChromeOS, browser di TV e console:** inserisci manualmente indirizzo e porta e lascia vuoti nome utente e password.
4. Quando l’altro dispositivo usa effettivamente il proxy, il primo telefono chiede se il dispositivo è tuo. La semplice apertura della pagina di configurazione o di `/proxy.pac` non fa comparire la richiesta. Tocca **Sì** una volta per questa sessione.

Il file `/proxy.pac` invia i siti pubblici attraverso il telefono senza passare a una connessione diretta in caso di errore e lascia diretti solo gli indirizzi della rete di casa. Tramite proxy, browser, video e download passano dal telefono, mentre la maggior parte dei giochi online e alcune app ignorano il proxy e non ci passano. Un altro telefono Android con Workbench VPN invia tutte le app attraverso il primo telefono, comprese le chiamate e i giochi UDP quando il server supporta UDP. Quando la condivisione termina, disattiva il proxy sull’altro dispositivo per ripristinare l’accesso a internet.

## Apple TV, Samsung, LG o Xbox

- **Xbox (Series X|S, One):** non ha un’impostazione proxy. Usa il pulsante **Condividi la VPN tramite Wi-Fi** in Proxy Workbench su Windows 11 24H2+ (in **TV e console**, avviato come amministratore, DNS manuale `1.1.1.1` / `1.0.0.1` sulla console), un hotspot mobile Windows con **Tutto il computer**, un cavo Ethernet con la condivisione della connessione internet di Windows oppure un router. Vedi [Xbox](xbox.it.md).
- **Apple TV (tvOS):** i modelli per uso domestico non hanno un menu proxy manuale nelle impostazioni Wi-Fi (solo profili di configurazione tramite MDM). Vedi [Apple TV tramite VPN](apple-tv.it.md) per le app gratuite dell’App Store (tvOS 17+), il gateway domestico Linux, il mirroring AirPlay, un cavo HDMI o un router.
- **Samsung (Tizen) e LG (webOS):** di solito i modelli per uso domestico non hanno un menu proxy (solo IP e DNS). Collega un computer con un cavo HDMI e duplica l’intero schermo.
- Il pulsante di trasmissione o AirPlay dentro un lettore video non serve: la TV carica il video da sola, senza passare dalla VPN. Duplica invece l’intero schermo (alcuni servizi a pagamento vietano il mirroring).

## Per chi se ne intende: un router

Il router ha bisogno di [un tuo server](i-have-a-key.it.md). I server gratuiti si fermano spesso e allora tutta casa resterebbe senza internet. In **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router → Router** l’app crea un file per un router con WireGuard o OpenClash e spiega cosa farne.

## Se non ha funzionato

- **Il telefono o il computer non chiede nulla.** La console deve essere sulla stessa rete di casa. La rete ospiti tiene separati i dispositivi. Se il firewall del computer chiede di consentire le connessioni in ingresso, autorizzale.
- **Funzionava, poi ha smesso.** Il router potrebbe aver assegnato un altro indirizzo al computer o al telefono, oppure la condivisione dal telefono potrebbe essersi interrotta. La pagina mostra quello attuale: inseriscilo di nuovo sulla console.
- **Internet non funziona dopo l’interruzione.** Disattiva il proxy nelle impostazioni di rete della console o della TV.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
