<!-- Generated. Edit packaging/readme/it.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Un cancello aperto dà su un sentiero luminoso verso un globo, un portatile e un telefono con un grande pulsante rotondo" width="100%"></picture>

# Proxy Workbench

**VPN e proxy gratuiti in una sola app. Un pulsante, nessun account.**

Premi **Connetti**: l’app cerca da sola un modo per aprire i siti bloccati e si connette.

<a href="#download"><img src="docs/assets/readme/download.it.svg" alt="Download" height="56"></a>

Windows · macOS · Linux · Android · iPhone con un’app dall’App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=versione&amp;color=0f9d6b" alt="versione" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=download&amp;color=0f9d6b" alt="download" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=licenza&amp;message=MIT&amp;color=0f9d6b" alt="licenza" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <b>Italiano</b> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Scarica 4.0.0

Scarica il primo file della tua riga. Su Windows e Mac non serve installare altro. Alla prima connessione l’app scarica da GitHub un altro componente, circa 20 MB.

<details>
<summary>Windows o macOS ti avvisa sul file? Ecco come controllarlo e aprirlo</summary>

Le versioni 4.0.0 per Mac e Windows non hanno la firma dell’editore, quindi il sistema mostra un avviso. Prima controlla che nessuno abbia sostituito il file: il suo SHA-256, un’impronta di 64 caratteri, deve corrispondere alla riga in [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Non aprire il file** se il controllo manca o non corrisponde. Un controllo corrispondente non conferma chi ha pubblicato il file.

Al posto di `FILE`, scrivi il nome del file:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Cosa fare quando il sistema mostra un avviso, passo dopo passo](docs/download-warnings.md#if-your-system-warns-about-a-download). Che Mac hai? Nel menu Apple, **Informazioni su questo Mac** indica il chip o il processore. Stai aggiornando? Prima [salva una copia dei tuoi dati](docs/storage.md#move-to-another-computer): chiudi l’app e copia da te l’intera cartella dei dati. La copia integrata non include i tuoi link VPN, i server e i proxy salvati.

</details>

| Sistema | Download |
| --- | --- |
| **Windows** (x64, quasi tutti i PC) | [Programma di installazione](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portatile](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip Apple (M1 e successivi) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, processore Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 o successivo (ARM64, la maggior parte dei telefoni) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Tre modi per connettersi, senza app nostra](docs/start/phone-iphone.it.md) |
| Qualsiasi sistema con Python 3.11 o successivo | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Installazione](docs/manual.en.md#install) |

[Tutti i download](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Codice sorgente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

GitHub non si apre? [Passa l’app senza internet](docs/start/without-internet.it.md).

<p align="center"><a href="docs/start/connect.it.md"><img src="docs/assets/screenshots/open/connected.webp" alt="La pagina Internet: connessione attiva, paese e grande pulsante rotondo" width="76%"></a> <a href="docs/start/phone-android.it.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN sul telefono: connessa, con paese e velocità" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Aprire siti bloccati

Una VPN gratuita per computer e telefono.

**1.** Apri l’app e scegli **Internet**.

**2.** Premi **Connetti**. L’app ti chiede una volta se può usare server gratuiti di altre persone.

**3.** Aspetta **Sei connesso** o **Attivo, senza server** e apri il sito.

**[Come connettersi, passo dopo passo →](docs/start/connect.it.md)**

</td>

<td width="50%" valign="top">

### Trovare proxy funzionanti

Indirizzi gratuiti per test, script e programmi.

**1.** Scegli **Verifica** e scrivi un sito da controllare, oppure lascia vuoto il campo.

**2.** Premi **Cerca**. L’app tiene solo i proxy che riescono davvero ad aprire quel sito.

**3.** Premi **Copia**, oppure dai al tuo programma un indirizzo che cambia proxy da solo.

**[Come trovare proxy, passo dopo passo →](docs/start/find-free-proxies.it.md)**

</td>

</tr>
</table>

## Gratis o con un proxy o server tuo

L’app è sempre gratuita. Comincia con un pulsante. Se vuoi un indirizzo stabile, usa un proxy che hai comprato. Hai comprato una VPN? Usa l’app di quella VPN.

|  | Server gratuiti di altre persone | Un proxy tuo | Un server tuo, per chi se ne intende |
| --- | --- | --- | --- |
| **Costo** | Gratis | Quello che chiede il fornitore | Il noleggio di un piccolo server, pagato a un servizio di hosting |
| **Velocità** | Cambia ogni volta. L’app sceglie il più veloce che trova | Di solito costante, dipende dal fornitore | Costante, non lo condividi con altri |
| **Chi vede i siti che apri** | La persona che gestisce il server. Con un proxy gratuito o senza server, anche il tuo operatore internet | Il venditore e il tuo operatore internet | Il servizio di hosting può vedere gli indirizzi e sa chi paga |
| **Va bene per** | Siti, notizie e video. Non per password o operazioni bancarie | Uso quotidiano, un indirizzo stabile, un paese a scelta | Uso quotidiano, posta e lavoro, da condividere con la famiglia |
| **Come iniziare** | [Premi un pulsante](docs/start/connect.it.md) | [Incolla la riga del venditore](docs/start/own-proxy.it.md) | [Lascia che l’app lo configuri](docs/start/own-server.it.md) |

## Tutto quello che puoi fare

| Cosa può fare | Sul computer | Su un telefono Android |
| --- | --- | --- |
| Aprire i siti bloccati con un pulsante | ✓ | ✓ |
| Scegliere il paese | ✓ | ✓ |
| Connettersi con un proxy tuo | ✓ | ✓ |
| Lasciare la banca fuori dalla VPN | ✓ | ✓ |
| Scoprire perché un sito non si apre | ✓ | ✓ |
| Trovare un modo accettato dai servizi di IA | ✓ |  |
| Far funzionare di nuovo Telegram senza server | ✓ |  |
| Tenere server di riserva per le reti dove si aprono solo i siti autorizzati | ✓ | ✓ |
| Trovare proxy gratuiti e provarli sui tuoi siti | ✓ |  |
| Un indirizzo per i programmi, con proxy che cambiano dietro le quinte | ✓ |  |
| Passare l’app senza internet | ✓ | ✓ |
| Riconnettersi dopo il riavvio | ✓ | ✓ |
| Aggiornarsi da sola | ✓ | ✓ |
| API, MCP, n8n e Docker | ✓ |  |

L’app ti è stata utile? Metti una stella in cima a questa pagina: così la troveranno anche altre persone.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### VPN sul computer

- **[Un pulsante](docs/start/connect.it.md).** L’app cerca da sola un modo: senza server, tramite server gratuiti o proxy gratuiti verificati.
- **[Paese](docs/start/connect.it.md).** Il più veloce o uno qualsiasi dell’elenco.
- **[Il tuo proxy](docs/start/own-proxy.it.md).** Incolla la riga del venditore e premi **Verifica e connetti**.
- **[Quando un server smette di funzionare](docs/start/connect.it.md),** l’app passa al successivo che funziona. Se hai consentito l’uso di server gratuiti, può passare a uno di quelli.
- **[Tutto il computer o il browser](docs/start/whole-computer.it.md).** Con un interruttore fai passare tutti i programmi dalla VPN. Senza, la VPN serve il browser e la maggior parte dei programmi.
- **[Quali siti](docs/start/whole-computer.it.md).** Tutti, solo quelli nell’elenco o tutti tranne quelli, per esempio la banca.
- **[Siti che devono aprirsi](docs/start/connect.it.md).** Indicane fino a otto: l’app si connette solo attraverso un modo che li apre tutti.
- **[Nascondere sempre il mio indirizzo](docs/start/connect.it.md).** L’app evita i modi senza server. Se **Tutto il computer** è disattivato, le chiamate dal browser e da alcuni programmi possono comunque passare fuori dalla VPN.
- **[Restare senza connessione se cade la VPN](docs/start/whole-computer.it.md).** All’inizio è disattivato. I siti nel browser aspettano la VPN invece di aprirsi senza. Per tutti i programmi, attiva anche **Tutto il computer**.
- **[Riconnessione dopo il riavvio](docs/start/connect.it.md)** se selezioni **Connetti all’avvio del computer**. Con **Tutto il computer** attivo, premi tu **Connetti**: il sistema chiede il permesso ogni volta.
- **[Menu accanto all’orologio](docs/start/connect.it.md)** su Mac. Su Windows, attiva prima **Modalità avanzata**, poi **Come funziona → Il livello in background → Mostra l'icona nella barra delle applicazioni** e premi **Applica**.
- **[Un sito senza server](docs/start/site-does-not-open.it.md).** L’app invia il nome del sito a pezzi: alcuni filtri non lo riconoscono.
- **[Telegram](docs/start/telegram.it.md).** I messaggi tornano senza server e senza account altrove.
- **[DNS cifrato](docs/manual.en.md#open).** L’app chiede gli indirizzi dei siti tramite un canale protetto. Se non riceve risposta, li chiede alla rete come prima.
- **[Un altro indirizzo](docs/manual.en.md#open).** Scegli un altro server oppure ottieni un nuovo indirizzo per il tuo modem, proxy mobile o server cloud.
- **[Perché un sito non si apre](docs/start/site-does-not-open.it.md).** Scrivi l’indirizzo: ricevi una spiegazione semplice e un pulsante che può aiutare.

### Android

- **[Lo stesso pulsante sul telefono](docs/start/phone-android.it.md).** Un’app nostra, senza computer né account.
- **[Paesi](docs/start/phone-android.it.md).** Il più veloce o quello che scegli.
- **[Quali app usano la VPN](docs/start/phone-android.it.md).** Puoi lasciare fuori la banca e altre app.
- **[Il tuo proxy](docs/start/phone-android.it.md).** Incolla la riga del venditore o scansiona un codice.
- **[Un sito non si apre?](docs/start/phone-android.it.md)** Il telefono ne cerca da solo il motivo.
- **[Condividere con una persona vicina](docs/start/without-internet.it.md).** L’app passa da un telefono all’altro anche senza internet.

L’app Android è stata provata in un emulatore con Android 10 e 14 e si è connessa su un telefono vero. Non è ancora stata provata su una rete con blocchi reali.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN sul telefono: connessa, con paese e velocità" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: la pagina Paesi, con barre che mostrano la velocità di risposta" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: la pagina Il mio proxy con il pulsante Verifica e connetti" width="30%"></p>

### iPhone, tre modi

- **[Senza niente di tuo](docs/start/phone-iphone.it.md).** Il computer trova server gratuiti e dà al telefono un elenco che si aggiorna da solo.
- **[Senza app](docs/start/phone-iphone.it.md).** L’iPhone si connette a internet tramite il computer, sulla stessa rete Wi-Fi.
- **[Con il tuo proxy](docs/start/phone-iphone.it.md).** Dopo aver ricevuto un codice dal computer, il telefono funziona anche senza computer.

Questi modi sono stati provati senza un iPhone vero.

### Servizi di IA

- **[Un controllo vero](docs/start/ai-services.it.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral: ognuno accetta il tuo indirizzo e il tuo paese?
- **[Trova un modo e connettiti](docs/start/ai-services.it.md).** Seleziona i servizi che ti servono: l’app cerca un indirizzo accettato da tutti.

### Reti che aprono solo i siti autorizzati

- **[Un controllo](docs/start/allowed-sites-only.it.md).** Scopri se la tua rete è una di queste. Per ora l’app conosce solo i siti approvati di un paese. La guida spiega come fare la verifica a mano.
- **[Prepara una riserva](docs/start/allowed-sites-only.it.md).** Finché la rete è aperta, l’app salva fino a 200 server attivi per il giorno in cui non si può più scaricare nulla.

Nessuno può garantire una via d’uscita da una rete così. Dipende dall’operatore e dalla zona e cambia ogni giorno.

### Per aiutare gli altri

- **[Passare l’app senza internet](docs/start/without-internet.it.md).** Con una chiavetta USB, via Wi-Fi o mostrando codici sullo schermo.
- **[Con una password](docs/start/without-internet.it.md).** Puoi trasferire i server funzionanti in un unico file protetto.
- **[Connettere un telefono](docs/start/phone-iphone.it.md)** con un codice QR.

### Proxy

- **[Elenchi gratuiti](docs/start/find-free-proxies.it.md).** 112 elenchi pubblici sono già attivi; puoi aggiungere i tuoi.
- **[Proxy tuoi, in qualsiasi formato](docs/start/own-proxy.it.md).** Incolla una riga, una tabella, un messaggio del fornitore o un link.
- **[Una VPN tramite proxy gratuiti](docs/start/free-proxies-vpn.it.md).** L’app si connette solo se i tuoi siti si aprono attraverso il proxy.
- **[Controlli sui tuoi siti](docs/start/check-my-list.it.md).** Richieste vere, ripetute quando vuoi, con la risposta che ti aspetti.
- **[Paese, velocità e tempo di risposta](docs/speed-test.md)** di ogni proxy.
- **[Il tuo indirizzo](docs/manual.en.md#check).** Scopri se un proxy lo mostra al sito.
- **[Certificati falsificati](docs/start/free-proxies-vpn.it.md).** L’app scarta i proxy che vengono sorpresi a sostituire il certificato di un sito controllato.
- **[Motivi](docs/manual.en.md#check).** Ogni errore ha una spiegazione: nessuna risposta, password errata, rifiuto del sito e altro.
- **[Cronologia](docs/manual.en.md#check).** I controlli precedenti restano, così vedi quali proxy durano.
- **[Programmazione](docs/schedule-cli.md).** L’app ripete i controlli agli orari scelti, anche su un server di casa.
- **[Account a pagamento](docs/provider-adapters.md).** Carica l’elenco dal fornitore e confronta i fornitori sui tuoi siti.
- **[Facile sul router di casa](docs/start/find-free-proxies.it.md).** Se il router rifiuta nuove connessioni, la ricerca rallenta e riprova.

<a href="docs/start/find-free-proxies.it.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="L’app ha trovato proxy funzionanti e mostra il pulsante Copia" width="100%"></a>

### Un indirizzo per i tuoi programmi

- **[Un indirizzo](docs/start/one-address.it.md),** `127.0.0.1:8899` con nome utente e password, accetta HTTP e SOCKS5 e assegna un proxy funzionante a ogni connessione.
- **[Cambio automatico](docs/exit-rotation.md)** se cade una connessione o ogni pochi minuti, quando lo attivi. Se un sito https:// rifiuta la connessione, premi **Cambia ora** o chiedi allo script di farlo.
- **[Proxy tuoi e a pagamento](docs/exit-rotation.md)** partecipano anche loro; quelli a pagamento hanno un limite giornaliero.
- **[Proxy mobili](docs/exit-rotation.md).** L’app chiama il link del fornitore e aspetta il nuovo indirizzo.
- **[Tenere lo stesso indirizzo](docs/manual.en.md#gateway).** Un nome di sessione nel login mantiene lo stesso proxy per il tempo che scegli.
- **[Gruppi](docs/group-ports.md).** Una porta per un paese, un’altra per un altro compito.
- **[La tua rete di casa](docs/manual.en.md#gateway).** Gli altri dispositivi possono usare l’indirizzo con una password.

### Esportare

- **[File](docs/manual.en.md#export).** TXT, CSV, JSON, un elenco per proxychains, un file PAC o un formato tuo.
- **[Browser antidetect](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin e Kameleo.
- **[Clash e sing-box](docs/manual.en.md#export).** Profili pronti per questi client.
- **[Un tuo intervallo IPv6](docs/ipv6-prefix.md).** Un server a noleggio diventa un proxy con un nuovo indirizzo a ogni connessione.

### Automazione

- **[API](docs/api.md).** Avvia i controlli e leggi i risultati con HTTP locale.
- **[MCP](docs/mcp-status.md).** Un server locale per agenti IA. Legge soltanto, finché non gli dai altri permessi.
- **[n8n](docs/n8n.md).** Nodi della community `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Controlli, API e gateway su un server o NAS.
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- Anche un’**[estensione per il browser](docs/browser-extension.md)** per Chrome e Firefox. Ci sono file pronti anche per [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) e [Crawlee](docs/crawlee.md).
- **[Riga di comando](docs/guide.md).** Quasi tutto funziona anche dal terminale: `proxy-workbench --help` con il pacchetto Python, `proxy-workbench-cli --help` con il programma di installazione per Windows.

### Comodità e privacy

- **12 lingue,** tema scuro e chiaro.
- **[L’app si aggiorna da sola](docs/auto-update.md)** da GitHub e controlla prima il file. Su Mac l’ultimo passaggio spetta a te; Android potrebbe chiederti conferma. Puoi disattivare questa funzione.
- **Nessun account** e nessuna statistica d’uso.
- **[I tuoi link e risultati restano sul computer](docs/privacy.md),** nella stessa cartella delle impostazioni.
- **[Passare a un altro computer](docs/start/new-computer.it.md).** Chiudi l’app e copia da te l’intera cartella dei dati. La copia integrata non include i tuoi link VPN, i server e i proxy salvati.

### Per chi se ne intende

- **[Connetti il tuo server](docs/start/i-have-a-key.it.md).** Link e abbonamenti: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard e AmneziaWG.
- **[Un nuovo server, tutto in una volta](docs/start/own-server.it.md).** Noleggiane uno con Debian o Ubuntu. L’app mostra ogni modifica e poi lo configura.
- **[Condividere la connessione](docs/start/help-relatives.it.md).** Una persona vicina usa internet dal tuo computer, con un limite giornaliero scelto da te.
- **[Un server d’ingresso tuo](docs/start/own-entry-server.it.md).** Sette passaggi: l’indirizzo viene controllato prima che tu paghi altro.
- **[Tor](docs/start/connect.it.md).** Sul computer serve Tor Browser. Include bridge per le reti che bloccano Tor.
- **[Cloudflare WARP](docs/start/connect.it.md).** L’app ti procura un link gratuito dopo che accetti le condizioni di Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Funziona con il client console di Psiphon e il suo file di impostazioni, che devi procurarti.
- **[Quando non funziona nient’altro](docs/manual.en.md#open).** Un tunnel tramite DNS o un server per le chiamate (TURN).
- **[Aiutare altre persone a raggiungere Tor](docs/manual.en.md#open).** Il tuo computer inoltra traffico cifrato negli orari che scegli.
- **[Raccontare cosa funziona con il tuo operatore](docs/manual.en.md#open).** Un testo senza dati personali, che puoi leggere prima di inviarlo.

Per cominciare non ti serve niente di tutto questo. Prova prima il pulsante unico.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## Guide in base a quello che ti serve

Non sai da dove cominciare? [Quattro domande ti portano alla pagina giusta](docs/start/choose.it.md).

- **Aprire i siti:** [su questo computer](docs/start/connect.it.md) · [su Android](docs/start/phone-android.it.md) · [su iPhone](docs/start/phone-iphone.it.md) · [con il mio proxy](docs/start/own-proxy.it.md) · [servizi di IA](docs/start/ai-services.it.md) · [Telegram](docs/start/telegram.it.md) · [su tutto il computer](docs/start/whole-computer.it.md)
- **Proxy:** [trovarne gratis](docs/start/find-free-proxies.it.md) · [connettersi tramite proxy](docs/start/free-proxies-vpn.it.md) · [controllare un elenco](docs/start/check-my-list.it.md) · [un indirizzo per un programma](docs/start/one-address.it.md) · [script, agenti IA, n8n](docs/start/api-mcp-n8n.it.md)
- **Dare l’app a qualcuno:** [senza internet](docs/start/without-internet.it.md)
- **Problemi:** [non funziona](docs/start/it-does-not-work.it.md) · [un sito non si apre](docs/start/site-does-not-open.it.md) · [si aprono pochi siti](docs/start/allowed-sites-only.it.md) · [passare a un nuovo computer](docs/start/new-computer.it.md) · [rimuovere l’app](docs/start/remove-the-app.it.md)
- **Per chi se ne intende:** [il proprio server](docs/start/i-have-a-key.it.md) · [un nuovo server](docs/start/own-server.it.md) · [il proprio server d’ingresso](docs/start/own-entry-server.it.md) · [condividere la connessione](docs/start/help-relatives.it.md)

[Guida per gli utenti](docs/manual.en.md) · [Tutti i documenti](https://davidvoitenko.github.io/proxy-workbench/guides.it.html) · [Sito web](https://davidvoitenko.github.io/proxy-workbench/)

## Cosa sapere prima di iniziare

- Nessun modo funziona su tutte le reti. L’app ne prova diversi, ma a volte non funziona nessuno.
- Il progetto non ha server propri e non vende nulla. Server e proxy gratuiti appartengono a sconosciuti: non inserire password e non aprire la banca tramite loro.
- Una VPN nasconde il tuo indirizzo ai siti, ma non a chi gestisce il server.
- Un controllo riuscito vale per quel sito e in quel momento.
- Le leggi sulle VPN e sui siti bloccati cambiano da un paese all’altro. Informati su quelle che valgono dove vivi.
- L’app Android è stata provata in un emulatore con Android 10 e 14 e si è connessa su un telefono vero. Non è ancora stata provata su una rete con blocchi reali.
- La VPN sul computer è stata provata con un componente reale, un server Ubuntu reale e la rete Tor reale, ma non ancora in una rete con blocchi reali. [Cosa è stato verificato](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Privacy

Nessun account, analisi d’uso o invio automatico di errori. Link e risultati restano sul tuo computer.<br>
I siti, i server e i proxy a cui ti connetti vedono le tue richieste. [Cosa viene salvato e dove](docs/privacy.md)

## Per chi sviluppa

Python 3.11 o successivo, un’interfaccia web locale e un’app Android nativa. [Com’è organizzato e verificato il codice](CONTRIBUTING.it.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Piani](docs/next.it.md) · [Novità](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

Raccontaci cosa funziona nel tuo paese e cosa no: [Discussioni](https://github.com/DavidVoitenko/proxy-workbench/discussions), in qualsiasi lingua. Vuoi scrivere codice? Scegli una [prima attività adatta](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue): indica i file e come verificare il risultato. I passaggi sono in [CONTRIBUTING.md](CONTRIBUTING.it.md).

Grazie a tutte le persone che hanno dato una mano:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Licenza

[MIT](LICENSE). L’app per Android ha una licenza a parte, [GPL-3.0](native/android-vpn/LICENSE).
