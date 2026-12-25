---
layout: guide
lang: it
title: "Una VPN personale sicura: cosa comprare e dove"
description: "Quale server scegliere, quanto costa, come pagare e cosa fare dopo. Prezzi dei venditori, data e collegamenti."
entrance: expert
order: 29
---

# Una VPN personale sicura: cosa comprare e dove

[English](buy-own-vpn.md)

<!-- {% comment %} Il sito mostra qui la propria nota sulla versione. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non ne trovi una più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Noleggi un piccolo server e Proxy Workbench lo trasforma in una VPN tutta per te. Costa circa 2–7 dollari o euro al mese; l’app è gratuita. Non serve usare il terminale sul computer. Potresti dover incollare uno o due comandi già pronti nella console del server, sul sito dell’hosting.

**Il pulsante che ti serve: Una VPN sicura tutta tua**. Lo trovi nella pagina **Strumenti** e in **Internet → Tutti i metodi e le impostazioni**.

## Ti serve davvero?

| | Server gratuiti | Un tuo server | Una VPN a pagamento già pronta |
| --- | --- | --- | --- |
| Prezzo | 0 | circa 2–7 $ o 2–7 € al mese | vedi il venditore |
| Configurazione | un pulsante | ordine presso un hosting e tre passaggi nell’app | di solito la loro app e un account |
| Chi vede quali siti apri | il proprietario del server, uno sconosciuto | l’hosting può vedere gli indirizzi a cui si collega il server | l’azienda; sai cosa registra solo da quanto dichiara |
| Chi altro usa l’indirizzo | chiunque | solo tu e chi ha ricevuto una chiave | altri clienti |
| Quanti paesi | tanti, ma non sempre | uno per server | di solito tanti |
| Che cosa può succedere | il server sparisce da un giorno all’altro | l’indirizzo viene bloccato e devi cambiarlo | i siti riconoscono l’indirizzo condiviso e lo rifiutano |

Non hai ancora deciso? Prova il pulsante gratuito **Connetti**. Non usare server gratuiti per password, banca o lavoro: per queste cose serve un tuo server o un’azienda di cui ti fidi.

Un tuo server non ti rende invisibile. L’hosting sa chi paga. Un sito a cui accedi sa chi sei. L’indirizzo è sempre lo stesso e lo usi solo tu: i siti possono riconoscerti da quello.

## Cosa comprare

Si chiama VPS o «server virtuale». Al momento dell’ordine scegli:

- **Memoria:** basta 1 GB, va bene anche 512 MB. Non serve pagare di più.
- **Sistema:** Ubuntu o Debian senza programmi aggiuntivi. Evita immagini con WordPress, LEMP o Plesk: il loro server web occupa la porta che serve alla VPN. In Amazon Lightsail scegli la scheda **OS Only**.
- **Indirizzo:** un IPv4 dedicato. I piani più economici a volte offrono solo IPv6 e non vanno bene.
- **Traffico:** di solito 500 GB al mese bastano a una persona. Un’ora di video ad alta definizione consuma alcuni gigabyte. Alcuni venditori sommano il traffico in entrata e in uscita: in quel caso ti resta metà di 1 TB. Informati su cosa succede oltre il limite: qualcuno rallenta il server, qualcun altro addebita un costo. Su Amazon Lightsail ogni gigabyte in più costa da 0,09 $; 100 GB costano più del server.
- **Durata:** a ore oppure un mese. Non pagare subito un anno.
- **Chiave SSH:** incolla la riga fornita dall’app. La crea il pulsante **Crea una chiave per il server**.

Non servono pannelli di controllo, copie di sicurezza, licenze o un secondo indirizzo.

## Quale paese

- **Più è vicino, più è veloce.** Di solito un paese vicino è meglio di un altro continente.
- **I siti che ti servono devono essere disponibili lì.** I servizi di IA e video non funzionano in tutti i paesi.
- **Vuoi nascondere il tuo paese?** Scegline un altro per il server.
- **Le leggi cambiano.** Controlla cosa è permesso dove vivi e dove si trova il server. Sei responsabile di quello che viene fatto tramite il tuo server.

Alcuni siti, a volte anche una banca, riconoscono gli indirizzi dei centri dati e li rifiutano, anche se il server è solo tuo. Perciò inizia con un’ora o un mese e prova i siti che ti servono.

## Come pagare e cosa potrebbero chiederti

- La maggior parte dei venditori accetta carte e PayPal. Non tutti accettano criptovalute.
- La carta della tua banca potrebbe essere rifiutata all’estero. Prima di inserire i dati, controlla sul sito del venditore i metodi accettati.
- A volte non accettano carte virtuali o prepagate.
- A un nuovo cliente potrebbero chiedere di verificare il numero di telefono o mostrare un documento. Inserisci dati veri: un ordine con dati inventati o di un’altra persona potrebbe essere annullato.
- Durante l’ordine disattiva VPN e proxy. Alcuni venditori lo chiedono.

## Come provarlo spendendo poco

1. Scegli il pagamento a ore. Un server per una sera costa pochi centesimi.
2. Configuralo e apri i siti che ti servono.
3. Non va bene? **Elimina** il server dal sito dell’hosting. Anche un server semplicemente spento continua a costare.

Se non puoi pagare a ore, controlla se sono previsti rimborsi e scegli un mese.

## Venditori di server

**Non riceviamo denaro e non consigliamo nessun venditore in particolare.** I collegamenti sono normali e non ci fanno guadagnare. I venditori sono in ordine alfabetico.

La tabella include venditori conosciuti che, il giorno del controllo, rispettavano questi criteri:

- il prezzo è sul loro sito e si vede senza account;
- c’è un piano fino a 7 $ o 7 € al mese, prima delle tasse, con almeno 512 MB di memoria, Ubuntu o Debian e un IPv4 dedicato;
- è il prezzo per un mese, senza impegno annuale;
- il sito indica i metodi di pagamento.

Non essere in tabella non significa essere un cattivo venditore. Abbiamo letto i siti, ma non abbiamo comprato da queste aziende.

<!-- sellers: day -->
Il 23 dicembre 2026 abbiamo letto prezzi e regole sui siti dei venditori. Potrebbero essere cambiati: controlla la pagina del venditore prima di pagare.
<!-- /sellers: day -->

<!-- sellers: servers -->
| Venditore | Piano più piccolo adatto | Dove | Come pagare | Cosa chiedono | Come provare |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), USA [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB di memoria, 1 TB di traffico. **5 $** al mese, 0,0075 $ all’ora | USA, Canada, 7 paesi europei, India, Indonesia, Giappone, Singapore, Australia, Brasile | Carte, PayPal, Google Pay | Numero di telefono: il codice arriva via SMS | A ore. Il credito residuo viene rimborsato su richiesta: tutto se chiudi l’account nei primi 7 giorni, poi meno 5 $ |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), USA [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB di memoria, 1 TB di traffico totale in entrata e uscita. **5 $** al mese, 0,0067 $ all’ora. Il piano da 3,50 $ non ha IPv4 e non va bene | USA, Canada, 6 paesi europei, 8 località in Asia e Australia, Brasile | La maggior parte delle carte di credito | Numero di telefono con codice, indirizzo, metodo di pagamento | A ore. AWS promette fino a 200 $ di credito ai nuovi clienti |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Germania [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB di memoria, traffico senza limite fisso, «fair use». **6,40 €** al mese. Per un mese si pagano inoltre 2 € una volta; le tasse dipendono dal paese | Europa, America, Asia, Australia | Carte, PayPal. In euro anche bonifico e Skrill. Niente criptovalute | Non indicato nelle pagine lette | Un privato può recedere nei primi 14 giorni |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), USA [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB di memoria, 500 GB di traffico. **4 $** al mese, 0,00595 $ all’ora | USA, Canada, Paesi Bassi, Germania, Regno Unito, India, Singapore, Australia | Carte, PayPal, Google Pay, Apple Pay, Alipay; stablecoin non per tutti. Niente carte virtuali o prepagate | Un metodo di pagamento. PayPal: verifica con addebito di 5 $ | Al secondo. Nessun rimborso |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Germania [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB di memoria, 20 TB di traffico; a Singapore 500 GB. **5,49 €** al mese, 0,0088 € all’ora. Con IPv4, senza IVA, in Finlandia. In Germania 6,49 €, a Singapore 7,99 €. Quel giorno i piani Cost-Optimized risultavano «non disponibili» | Germania, Finlandia, Singapore; gli USA costano di più | Carte, PayPal, addebito SEPA, bonifico. Niente Apple Pay o criptovalute | Potrebbero chiedere passaporto o carta d’identità, oppure un pagamento anticipato con la tua carta. Chiedono di registrarsi senza VPN | A ore |
| [IONOS](https://www.ionos.com/servers/vps-usa), Germania [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB di memoria, traffico illimitato. **6 $** al mese. Sul sito USA; può aggiungersi l’imposta | USA, Regno Unito, Germania, Spagna | Visa, Mastercard, American Express, Discover, PayPal (sito USA) | Non indicato nelle pagine lette | Rimborso entro 30 giorni. Puoi annullare in qualsiasi momento |
| [Kamatera](https://www.kamatera.com/pricing/), USA e Israele [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB di memoria, 5 TB di traffico. **4 $** al mese | USA, Canada, 7 paesi europei, Israele, Hong Kong, Giappone, Singapore, Australia | Carte intestate al titolare. PayPal dopo il primo pagamento con carta | Carta con verifica bancaria (3-D Secure). Senza, deposito di 10 $ | Un server gratis per 30 giorni, fino a 1 TB di traffico; serve una carta. Eliminalo prima della scadenza, altrimenti parte il pagamento automatico. Il mese in corso non viene rimborsato |
| [LunaNode](https://www.lunanode.com/pricing), Canada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB di memoria, 1 TB di traffico. **3,50 $** al mese, 0,00486 $ all’ora | Canada (Toronto) | Carte, PayPal, Bitcoin | Chiede di registrarsi senza VPN o proxy. È consentita una VPN personale, non una pubblica | A ore, con pagamento anticipato. Il residuo viene rimborsato su richiesta |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Francia [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB di memoria, traffico illimitato; in Asia 500 GB. **4,49 €** al mese pagando mese per mese, senza IVA, per l’Irlanda. I 3,81 € mostrati sul sito richiedono un impegno di 12 mesi (il collegamento 6 riporta il listino pubblico). Quel giorno non era disponibile | Europa, USA, India, Singapore, Australia | Carte, PayPal | Potrebbero verificare l’ordine a mano e chiedere documenti | Un privato può recedere entro 14 giorni; si pagano i giorni già usati |
| [Vultr](https://www.vultr.com/pricing/), USA [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB di memoria, 1 TB di traffico. **5 $** al mese, 0,007 $ all’ora. 512 MB con IPv4 costa 3,50 $, solo vicino a New York. Il piano da 2,50 $ non ha IPv4. Dati dal listino pubblico (collegamento 2): la pagina dei prezzi non si apriva | 31 città in sei continenti | Carte, PayPal, Alipay, UnionPay, criptovalute tramite BitPay | Indirizzo email e metodo di pagamento | A ore. Nessun rimborso |
| [Webdock](https://webdock.io/en/pricing), Danimarca [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB di memoria, 1 TB di traffico in uscita. **2,15 €** al mese | Danimarca | Carte, PayPal | Non indicato nelle pagine lette | Durata minima: un mese. Nessun rimborso |
<!-- /sellers: servers -->

I numeri accanto ai nomi portano alle altre pagine che abbiamo consultato.

**Nome utente.** L’app te lo chiede. I siti dei venditori indicano:

<!-- sellers: logins -->
- Amazon Lightsail: `ubuntu` o `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. La console sul sito chiede una password: **Rescue → Reset Root Password** ne crea una
- LunaNode: `ubuntu` o `debian`
- OVHcloud: `ubuntu` o `debian`
- Vultr: `root`
- Webdock: su un server vuoto crea tu l’utente nel pannello (**Shell Users**): aggiungi la chiave e attiva **Passwordless Sudo**. `admin` è disponibile solo sulle immagini con server web, che non vanno bene
<!-- /sellers: logins -->

Per gli altri, controlla l’email che parla del server. Di solito è `root`.

## Come riconoscere un venditore poco affidabile

- Il prezzo è molto più basso degli altri in tabella, oppure promette «per sempre con un solo pagamento».
- Il sito non indica ragione sociale, indirizzo o regole sui rimborsi.
- Accetta solo criptovalute o bonifici a una persona privata.
- Promette «anonimato totale», «tutto è permesso» o «non verrà mai bloccato».
- Vende una chiave pronta o un «server VPN già configurato», invece di un server vuoto: il venditore mantiene l’accesso.
- Chiede la password della tua email o il file della chiave. A un vero hosting serve solo la riga che inizia con `ssh-ed25519`.

## Dopo l’acquisto: tre passaggi

1. **Acquista.** Nell’app apri **Tutti i metodi e le impostazioni → Una VPN sicura tutta tua** e premi **Crea una chiave per il server**. Copia la riga nel campo «Chiave SSH» dell’ordine. Il server è già pronto o non c’è quel campo? Copia il comando e incollalo nella console del server sul sito dell’hosting.
2. **Inserisci l’indirizzo.** È simile a `203.0.113.5` e si trova nel pannello dell’hosting o nell’email. Controlla il nome utente.
3. **Configura.** L’app mostra cosa cambierà sul server e la sua impronta. Confrontala con quella sul sito dell’hosting. Non la trovi? Accanto c’è un comando per mostrarla nella console del server. Se corrisponde, premi **Configura il server**, poi **Connetti**.

Sul telefono, dopo la configurazione premi **Mostra il codice al telefono** e inquadra il codice con la fotocamera. Approfondisci: [Android](phone-android.it.md), [iPhone](phone-iphone.it.md).

## Se non ha funzionato

- **«Il server non ha permesso l’accesso all’app. Controlla il nome utente: alcuni venditori usano ubuntu, debian o admin invece di root. Controlla anche che la chiave dell’app sia sul server.»** Controlla il nome utente e la chiave. Premi di nuovo **Crea una chiave per il server**: la chiave è la stessa. Incolla il comando nella console del server. Il nome nell’app deve essere quello usato per accedere alla console.
- **La console chiede una password.** Si trova nel pannello dell’hosting o nell’email sul server; spesso puoi reimpostarla lì. La console non accetta il testo incollato? Digita il comando.
- **«Il server è configurato, ma da qui non risponde. Apri queste porte nel firewall del pannello di hosting, poi premi “Connetti”: {ports}.»** Il sito dell’hosting ha un firewall proprio. Apri lì le porte indicate dall’app. All’inizio Amazon Lightsail apre solo le porte 22 e 80 per Ubuntu e Debian.
- **«Questo server non va bene. Prendi un normale server virtuale con Debian o Ubuntu»** oppure **«Un altro programma sul server, spesso un server web, occupa già una porta necessaria alla VPN. Reinstalla Ubuntu o Debian senza modifiche dal pannello di hosting (il server verrà cancellato), poi configurala di nuovo»**. Installa di nuovo Ubuntu o Debian senza programmi aggiuntivi dal pannello dell’hosting. Tutto ciò che c’è sul server verrà cancellato.
- **Un sito che ti serve rifiuta la connessione.** Prova un altro paese o venditore. Per i servizi di IA c’è un [controllo specifico](ai-services.it.md).
- **Non ti serve più.** Elimina il server dal sito dell’hosting, altrimenti continuerai a pagare.

Altre domande: [Configura un tuo server](own-server.it.md).

## Per mantenerlo sicuro

- **Aggiorna il sistema una volta al mese.** L’app non lo fa. Nella console del server digita `sudo -i`, poi `apt update && apt upgrade`, e riavvia il server dal pannello dell’hosting.
- **Proteggi l’account dell’hosting.** Chi riesce a entrarci controlla il server. Scegli una password che non usi altrove e attiva l’accesso in due passaggi.
- **Non dare a nessuno il file della chiave o la password del server.** Per un amico basta il codice o il collegamento dell’app. Ti chiederemo conto di quello che farà tramite il tuo server.

## Se ti serve un proxy, non una VPN

Un proxy cambia l’indirizzo di un programma o di un profilo del browser. Non cifra tutto quello che fa il computer. Il venditore vede quali siti apri attraverso il proxy. Acquista proxy con nome utente e password: senza, chiunque scopra l’indirizzo può usarli.

| Tipo | Che cos’è | A cosa serve | Prezzo ragionevole |
| --- | --- | --- | --- |
| Centro dati | L’indirizzo di un server | Rapido ed economico: controllare prezzi, script, siti senza protezioni rigide | circa 0,5–2,5 $ al mese per un indirizzo personale; circa 3 $ per cento condivisi |
| Residenziale | L’indirizzo di una connessione domestica | Siti che rifiutano i centri dati | circa 1–8 $ per GB |
| Mobile | L’indirizzo di una rete mobile | Siti con protezioni più rigide; per gli altri di solito è uno spreco | da 2 $ per GB o circa 10 $ al giorno per un indirizzo |

I proxy condivisi costano meno, ma un sito potrebbe averli bloccati per colpa di altri. Quelli residenziali si pagano a gigabyte: guardarci video diventa caro. Chiedi al venditore da dove arrivano gli indirizzi domestici e se i proprietari hanno dato il consenso.

### Venditori di proxy

I criteri sono gli stessi: prezzo visibile sul sito senza account, un primo acquisto piccolo senza telefonate o contratto e metodi di pagamento indicati sul sito. Non includiamo venditori che dichiarano di lavorare solo con aziende. **Non riceviamo denaro e non consigliamo nessun venditore in particolare.**

<!-- sellers: proxies -->
| Venditore | Centro dati | Residenziale | Mobile | Come pagare | Cosa chiedono | Come provare |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 0,50 $ per GB | 1 $ per GB | 2 $ per GB | Carte, Google Pay, Apple Pay, Alipay; criptovalute dopo verifica dell’identità | Un documento se paghi in criptovalute | Primo ordine da 5 $, poi da 50 $. Il venditore promette il rimborso del primo entro 7 giorni; le criptovalute non vengono restituite |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 condivisi a 3,50 $ al mese | 4 $ per GB | 8 $ per GB; quel giorno 4 $ con lo sconto | Carte, PayPal, Google Pay, Apple Pay, Alipay, criptovalute (non per tutti i tipi) | Non indicato nelle pagine lette | 3 giorni e 100 MB gratis, poi il piano si attiva da solo. Rimborso entro 14 giorni se hai usato al massimo il 20% |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 personali a 9 $ per 30 giorni | 7,35 $ per GB | 10,11 $ al giorno o 130 $ per 30 giorni per un indirizzo | Carte, PayPal, Google Pay, Apple Pay, Alipay, criptovalute | Con PayPal: prova della tua identità | Proxy residenziali: rimborso entro 24 ore se non funzionano e hai usato al massimo 100 MB. Le criptovalute non vengono restituite |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 1 $ al mese per un indirizzo | 5 $ per GB | 7,50 $ per GB | Carte, PayPal, Google Pay, Apple Pay. Niente criptovalute | Tutti compilano un modulo con azienda, contatti e motivo. Il venditore scrive di rifiutare almeno un quarto delle richieste | Piano minimo da 15 $ al mese, senza rimborsi. Prova gratuita solo su richiesta |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | da 0,49 $ per indirizzo; l’ordine indica la durata | 3,50 $ per GB | da 10 $ per indirizzo; l’ordine indica la durata | Carte, PayPal, criptovalute | Non indicato nelle pagine lette | Rimborso o un altro proxy entro 24 ore se non funziona |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 2,50 $ al mese per un indirizzo negli USA, minimo 5 indirizzi | 3,50 $ per GB | da 250 $ al mese | Carte, PayPal. Niente criptovalute | Non indicato nelle pagine lette | Prova gratuita senza carta. Centro dati: rimborso entro 2 giorni |
| [Webshare](https://www.webshare.io/pricing) | 100 condivisi a 2,99 $ al mese | 3,50 $ per GB | non indicato | Carte; Google Pay e Apple Pay sul telefono | Non indicato nelle pagine lette | 10 condivisi e 1 GB al mese gratis, senza carta. Rimborso entro 2 giorni con poco traffico |
<!-- /sellers: proxies -->

Non abbiamo fatto supposizioni: «non indicato» significa che le pagine lette non riportano quel prezzo. Potrebbe aggiungersi un’imposta.

### Controlla prima di un ordine grande

1. Compra la soluzione più piccola: un indirizzo, un gigabyte o un giorno.
2. Sul computer premi **Ho un proxy personale**; su Android apri **Altro → Il mio server o proxy**. Incolla la riga del venditore e premi **Verifica e connetti**.
3. Nella pagina [Velocità e pulizia](../vpn/speed-and-cleanliness.md) controlla il paese, la velocità e gli elenchi in cui compare l’indirizzo.
4. Apri il sito che ti serve. Funziona per un giorno o due? Allora puoi comprarne altri.

Non funziona? Scrivi subito al venditore: spesso hai solo uno o due giorni per chiedere il rimborso.

Qualcosa non funziona? Chiedi a un’IA o [scrivi al progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
