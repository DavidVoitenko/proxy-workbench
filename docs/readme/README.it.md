<!-- Generated. Edit packaging/readme/it.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <b>Italiano</b> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### VPN e proxy gratuiti in una sola app.<br>Un pulsante, nessun account.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=versione&amp;color=0f9d6b" alt="versione" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=download&amp;color=0f9d6b" alt="download" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=licenza&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="licenza" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.it.webp"><img src="../assets/screenshots/readme/connected-light.it.webp" alt="La pagina Internet: connessione attiva, paese e grande pulsante rotondo" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.it.webp"><img src="../assets/screenshots/readme/quick-start-found-light.it.webp" alt="L’app ha trovato proxy funzionanti e mostra il pulsante Copia" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=it) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Apri l’app e scegli **Internet**.
2. Premi **Connetti**. L’app ti chiede una volta se può usare server gratuiti di altre persone.
3. Aspetta **Sei connesso** o **Attivo, senza server** e apri il sito.

[Come connettersi, passo dopo passo](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Workbench VPN sul telefono: connessa, con paese e velocità" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN: la pagina Paesi, con barre che mostrano la velocità di risposta" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN: la pagina Il mio proxy con il pulsante Verifica e connetti" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. Scegli **Verifica** e scrivi un sito da controllare, oppure lascia vuoto il campo.
2. Premi **Cerca**. L’app tiene solo i proxy che riescono davvero ad aprire quel sito.
3. Premi **Copia**, oppure dai al tuo programma un indirizzo che cambia proxy da solo.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Come trovare proxy, passo dopo passo](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html)

<a id="know"></a>

## Cosa sapere prima di iniziare

| You use | Chi vede i siti che apri | Va bene per |
| --- | --- | --- |
| **Server gratuiti di altre persone**<br><sub>Gratis</sub> | La persona che gestisce il server. Con un proxy gratuito o senza server, anche il tuo operatore internet | Siti, notizie e video. Non per password o operazioni bancarie<br>**Never:** passwords and the bank |
| **Un proxy tuo**<br><sub>Quello che chiede il fornitore</sub> | Il venditore e il tuo operatore internet | Uso quotidiano, un indirizzo stabile, un paese a scelta<br>**Never:** passwords without HTTPS |
| **Un server tuo, per chi se ne intende**<br><sub>Il noleggio di un piccolo server, pagato a un servizio di hosting</sub> | Il servizio di hosting può vedere gli indirizzi e sa chi paga | Uso quotidiano, posta e lavoro, da condividere con la famiglia<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Nessun modo funziona su tutte le reti. L’app ne prova diversi, ma a volte non funziona nessuno.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- Le leggi sulle VPN e sui siti bloccati cambiano da un paese all’altro. Informati su quelle che valgono dove vivi.

Nessun account, analisi d’uso o invio automatico di errori. Link e risultati restano sul tuo computer. I siti, i server e i proxy a cui ti connetti vedono le tue richieste. [Cosa viene salvato e dove](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## Scarica 4.0.0

<a id="check-the-file"></a>

<details>
<summary>Windows o macOS ti avvisa sul file? Ecco come controllarlo e aprirlo</summary>

Le versioni 4.0.0 per Mac e Windows non hanno la firma dell’editore, quindi il sistema mostra un avviso. Prima controlla che nessuno abbia sostituito il file: il suo SHA-256, un’impronta di 64 caratteri, deve corrispondere alla riga in [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Non aprire il file** se il controllo manca o non corrisponde. Un controllo corrispondente non conferma chi ha pubblicato il file.

Al posto di `FILE`, scrivi il nome del file:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Cosa fare quando il sistema mostra un avviso, passo dopo passo](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. Che Mac hai? Nel menu Apple, **Informazioni su questo Mac** indica il chip o il processore. Stai aggiornando? Prima [salva una copia dei tuoi dati](../program/storage.md#move-to-another-computer)<sup>EN</sup>: chiudi l’app e copia da te l’intera cartella dei dati. La copia integrata non include i tuoi link VPN, i server e i proxy salvati.

</details>

| Sistema | Download |
| --- | --- |
| **Android** 10 o successivo (ARM64, la maggior parte dei telefoni) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Tre modi per connettersi, senza app nostra](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html) |
| **Windows** (x64, quasi tutti i PC) | [Programma di installazione](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portatile](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip Apple (M1 e successivi) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, processore Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Qualsiasi sistema con Python 3.11 o successivo | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Installazione](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Tutti i download](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Codice sorgente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

GitHub non si apre? [Passa l’app senza internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.it.html).

---

<a id="everything"></a>

# Tutto quello che puoi fare

## Simple

| Function | <sub>Sul computer</sub> | <sub>Su un telefono Android</sub> |
| --- | :---: | :---: |
| Aprire i siti bloccati con un pulsante | ✓ | ✓ |
| Scegliere il paese | ✓ | ✓ |
| Controllare la velocità, quanto è affidabile l’indirizzo e se qualcosa passa fuori dalla VPN | ✓ | ✓ |
| Connettersi con un proxy tuo | ✓ | ✓ |
| Trovare un modo accettato dai servizi di IA | ✓ | ✓ |
| Trovare proxy gratuiti e provarli sui tuoi siti | ✓ | ✓ |
| Scoprire perché un sito non si apre | ✓ | ✓ |
| Lasciare la banca fuori dalla VPN | ✓ | ✓ |
| Connettersi solo tramite un server che apre i siti che ti servono | ✓ | ✓ |
| Due server in fila: nessun gestore vede sia te sia i siti che apri | ✓ | ✓ |
| Bloccare i server di sconosciuti che falsificano i siti e non lasciar passare pagine senza cifratura | ✓ | ✓ |
| Bloccare pubblicità e sistemi di tracciamento mentre sei connesso | ✓ | ✓ |
| Scoprire se passano le chiamate e il traffico dei giochi | ✓ | ✓ |
| Tenere server di riserva per le reti dove si aprono solo i siti autorizzati | ✓ | ✓ |
| Passare l’app senza internet | ✓ | ✓ |
| Riconnettersi dopo il riavvio | ✓ | ✓ |
| La nostra app su una TV con Android TV o Google TV | – | ✓ |
| Far funzionare di nuovo Telegram senza server | ✓ | – |
| Escludere i paesi in cui non vuoi risultare | ✓ | – |
| Connettere una console, una TV o un router | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Ripristinare tutte le impostazioni prima di rimuovere l’app | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>VPN sul computer</b> · <b>19</b></summary>

- [Un pulsante](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html). L’app cerca da sola un modo: senza server, tramite server gratuiti o proxy gratuiti verificati.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Il tuo proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.it.html). Incolla la riga del venditore e premi **Verifica e connetti**.
- [Quando un server smette di funzionare](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html), l’app passa al successivo che funziona. Se hai consentito l’uso di server gratuiti, può passare a uno di quelli.
- [Tutto il computer o il browser](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.it.html). Con un interruttore fai passare tutti i programmi dalla VPN. Senza, la VPN serve il browser e la maggior parte dei programmi.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Quali siti](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.it.html). Tutti, solo quelli nell’elenco o tutti tranne quelli, per esempio la banca.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Nascondere sempre il mio indirizzo](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html). L’app evita i modi senza server. Se **Tutto il computer** è disattivato, le chiamate dal browser e da alcuni programmi possono comunque passare fuori dalla VPN.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Restare senza connessione se cade la VPN](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.it.html). All’inizio è disattivato. I siti nel browser aspettano la VPN invece di aprirsi senza. Per tutti i programmi, attiva anche **Tutto il computer**.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Riconnessione dopo il riavvio](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html) se selezioni **Connetti all’avvio del computer**. Con **Tutto il computer** attivo, premi tu **Connetti**: il sistema chiede il permesso ogni volta.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.it.html). I messaggi tornano senza server e senza account altrove.
- [Perché un sito non si apre](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.it.html). Scrivi l’indirizzo: ricevi una spiegazione semplice e un pulsante che può aiutare.

</details>

<details>
<summary><b>Proxy</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Proxy tuoi, in qualsiasi formato](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.it.html). Incolla una riga, una tabella, un messaggio del fornitore o un link.
- [Una VPN tramite proxy gratuiti](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.it.html). L’app si connette solo se i tuoi siti si aprono attraverso il proxy.
- [Controlli sui tuoi siti](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.it.html). Richieste vere, ripetute quando vuoi, con la risposta che ti aspetti.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Motivi](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Ogni errore ha una spiegazione: nessuna risposta, password errata, rifiuto del sito e altro.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [Lo stesso pulsante sul telefono](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html). Un’app nostra, senza computer né account.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.it.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html). Up to 30 that work now, by country. Copy them or connect through one.
- [Quali app usano la VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html). Puoi lasciare fuori la banca e altre app.
- [Il tuo proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html). Incolla la riga del venditore o scansiona un codice.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [Un sito non si apre?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html) Il telefono ne cerca da solo il motivo.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Condividere con una persona vicina](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.it.html). L’app passa da un telefono all’altro anche senza internet.

</details>

<details>
<summary><b>iPhone, tre modi</b> · <b>3</b></summary>

- [Senza niente di tuo](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html). Il computer trova server gratuiti e dà al telefono un elenco che si aggiorna da solo.
- [Senza app](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html). L’iPhone si connette a internet tramite il computer, sulla stessa rete Wi-Fi.
- [Con il tuo proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html). Dopo aver ricevuto un codice dal computer, il telefono funziona anche senza computer.

</details>

<details>
<summary><b>Servizi di IA</b> · <b>2</b></summary>

- [Un controllo vero](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.it.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral: ognuno accetta il tuo indirizzo e il tuo paese?
- [Trova un modo e connettiti](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.it.html). Seleziona i servizi che ti servono: l’app cerca un indirizzo accettato da tutti.

</details>

<details>
<summary><b>Reti che aprono solo i siti autorizzati</b> · <b>2</b></summary>

- [Un controllo](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.it.html). Scopri se la tua rete è una di queste. Per ora l’app conosce solo i siti approvati di un paese. La guida spiega come fare la verifica a mano.
- [Prepara una riserva](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.it.html). Finché la rete è aperta, l’app salva fino a 200 server attivi per il giorno in cui non si può più scaricare nulla.

Nessuno può garantire una via d’uscita da una rete così. Dipende dall’operatore e dalla zona e cambia ogni giorno.

</details>

<details>
<summary><b>Per aiutare gli altri</b> · <b>3</b></summary>

- [Passare l’app senza internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.it.html). Con una chiavetta USB, via Wi-Fi o mostrando codici sullo schermo.
- [Con una password](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.it.html). Puoi trasferire i server funzionanti in un unico file protetto.
- [Connettere un telefono](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html) con un codice QR.

</details>

<details>
<summary><b>Comodità e privacy</b> · <b>7</b></summary>

- 12 lingue, tema scuro e chiaro.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [L’app si aggiorna da sola](../program/auto-update.md)<sup>EN</sup> da GitHub e controlla prima il file. Su Mac l’ultimo passaggio spetta a te; Android potrebbe chiederti conferma. Puoi disattivare questa funzione.
- Nessun account e nessuna statistica d’uso.
- [I tuoi link e risultati restano sul computer](../privacy.md)<sup>EN</sup>, nella stessa cartella delle impostazioni.
- [Passare a un altro computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.it.html). Chiudi l’app e copia da te l’intera cartella dei dati. La copia integrata non include i tuoi link VPN, i server e i proxy salvati.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.it.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Per chi se ne intende

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Connetti il tuo server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.it.html). Link e abbonamenti: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard e AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Un nuovo server, tutto in una volta](https://davidvoitenko.github.io/proxy-workbench/start/own-server.it.html). Noleggiane uno con Debian o Ubuntu. L’app mostra ogni modifica e poi lo configura.
- [Condividere la connessione](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.it.html). Una persona vicina usa internet dal tuo computer, con un limite giornaliero scelto da te.
- [Un server d’ingresso tuo](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.it.html). Sette passaggi: l’indirizzo viene controllato prima che tu paghi altro.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Funziona con il client console di Psiphon e il suo file di impostazioni, che devi procurarti.
- [Quando non funziona nient’altro](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Un tunnel tramite DNS o un server per le chiamate (TURN).
- [Aiutare altre persone a raggiungere Tor](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Il tuo computer inoltra traffico cifrato negli orari che scegli.
- [Raccontare cosa funziona con il tuo operatore](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Un testo senza dati personali, che puoi leggere prima di inviarlo.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Siti che devono aprirsi](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html). Indicane fino a otto: l’app si connette solo attraverso un modo che li apre tutti.
- [Menu accanto all’orologio](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html) su Mac. Su Windows, attiva prima **Modalità avanzata**, poi **Come funziona → Il livello in background → Mostra l'icona nella barra delle applicazioni** e premi **Applica**.
- [Un sito senza server](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.it.html). L’app invia il nome del sito a pezzi: alcuni filtri non lo riconoscono.
- [DNS cifrato](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. L’app chiede gli indirizzi dei siti tramite un canale protetto. Se non riceve risposta, li chiede alla rete come prima.
- [Un altro indirizzo](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Scegli un altro server oppure ottieni un nuovo indirizzo per il tuo modem, proxy mobile o server cloud.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Il tuo indirizzo](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Scopri se un proxy lo mostra al sito.
- [Certificati falsificati](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.it.html). L’app scarta i proxy che vengono sorpresi a sostituire il certificato di un sito controllato.
- [Cronologia](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. I controlli precedenti restano, così vedi quali proxy durano.
- [Programmazione](../automation/schedule-cli.md)<sup>EN</sup>. L’app ripete i controlli agli orari scelti, anche su un server di casa.
- [Account a pagamento](../proxies/provider-adapters.md)<sup>EN</sup>. Carica l’elenco dal fornitore e confronta i fornitori sui tuoi siti.
- [Facile sul router di casa](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html). Se il router rifiuta nuove connessioni, la ricerca rallenta e riprova.

</details>

<details>
<summary><b>Un indirizzo per i tuoi programmi</b> · <b>7</b></summary>

- [Un indirizzo](https://davidvoitenko.github.io/proxy-workbench/start/one-address.it.html), `127.0.0.1:8899` con nome utente e password, accetta HTTP e SOCKS5 e assegna un proxy funzionante a ogni connessione.
- [Cambio automatico](../gateway/exit-rotation.md)<sup>EN</sup> se cade una connessione o ogni pochi minuti, quando lo attivi. Se un sito https:// rifiuta la connessione, premi **Cambia ora** o chiedi allo script di farlo.
- [Proxy tuoi e a pagamento](../gateway/exit-rotation.md)<sup>EN</sup> partecipano anche loro; quelli a pagamento hanno un limite giornaliero.
- [Proxy mobili](../gateway/exit-rotation.md)<sup>EN</sup>. L’app chiama il link del fornitore e aspetta il nuovo indirizzo.
- [Tenere lo stesso indirizzo](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Un nome di sessione nel login mantiene lo stesso proxy per il tempo che scegli.
- [Gruppi](../gateway/group-ports.md)<sup>EN</sup>. Una porta per un paese, un’altra per un altro compito.
- [La tua rete di casa](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Gli altri dispositivi possono usare l’indirizzo con una password.

</details>

<details>
<summary><b>Esportare</b> · <b>4</b></summary>

- [File](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, un elenco per proxychains, un file PAC o un formato tuo.
- [Browser antidetect](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin e Kameleo.
- [Clash e sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Profili pronti per questi client.
- [Un tuo intervallo IPv6](../gateway/ipv6-prefix.md)<sup>EN</sup>. Un server a noleggio diventa un proxy con un nuovo indirizzo a ogni connessione.

</details>

<details>
<summary><b>Automazione</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Avvia i controlli e leggi i risultati con HTTP locale.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Un server locale per agenti IA. Legge soltanto, finché non gli dai altri permessi.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Nodi della community `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Controlli, API e gateway su un server o NAS.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- Anche un’[estensione per il browser](../automation/browser-extension.md)<sup>EN</sup> per Chrome e Firefox. Ci sono file pronti anche per [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafana](../gateway/group-metrics.md)<sup>EN</sup> e [Crawlee](../automation/crawlee.md)<sup>EN</sup>.
- [Riga di comando](../program/guide.md)<sup>EN</sup>. Quasi tutto funziona anche dal terminale: `proxy-workbench --help` con il pacchetto Python, `proxy-workbench-cli --help` con il programma di installazione per Windows.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.it.webp"><img src="../assets/screenshots/readme/proxies-light.it.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.it.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.it.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## Guide in base a quello che ti serve

Non sai da dove cominciare? [Quattro domande ti portano alla pagina giusta](https://davidvoitenko.github.io/proxy-workbench/start/choose.it.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.it.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.it.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.it.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.it.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.it.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.it.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.it.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Proxy:** [trovarne gratis](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.it.html) · [connettersi tramite proxy](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.it.html) · [controllare un elenco](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.it.html) · [un indirizzo per un programma](https://davidvoitenko.github.io/proxy-workbench/start/one-address.it.html) · [script, agenti IA, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.it.html)
- **Dare l’app a qualcuno:** [senza internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.it.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.it.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.it.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.it.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.it.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.it.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.it.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.it.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.it.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.it.html)

[Guida per gli utenti](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Tutti i documenti](https://davidvoitenko.github.io/proxy-workbench/guides.it.html) · [Sito web](https://davidvoitenko.github.io/proxy-workbench/index.it.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

Raccontaci cosa funziona nel tuo paese e cosa no: [Discussioni](https://github.com/DavidVoitenko/proxy-workbench/discussions), in qualsiasi lingua. Vuoi scrivere codice? Scegli una [prima attività adatta](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue): indica i file e come verificare il risultato. I passaggi sono in [CONTRIBUTING.md](../contributing/CONTRIBUTING.it.md).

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

## Per chi sviluppa

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 o successivo, un’interfaccia web locale e un’app Android nativa. [Com’è organizzato e verificato il codice](../contributing/CONTRIBUTING.it.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Piani](../development/next.it.md) · [Novità](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## Licenza

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
