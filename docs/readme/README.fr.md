<!-- Generated. Edit packaging/readme/fr.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <b>Français</b> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### VPN et proxys gratuits dans une seule application.<br>Un bouton, sans compte.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=version&amp;color=0f9d6b" alt="version" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=t%C3%A9l%C3%A9chargements&amp;color=0f9d6b" alt="téléchargements" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=licence&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="licence" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.fr.webp"><img src="../assets/screenshots/readme/connected-light.fr.webp" alt="La page Internet indique que la connexion est établie, avec le pays et le grand bouton rond" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.fr.webp"><img src="../assets/screenshots/readme/quick-start-found-light.fr.webp" alt="L’application a trouvé des proxys fonctionnels et affiche le bouton Copier" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=fr) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Ouvrez l’application et choisissez **Internet**.
2. Cliquez sur **Se connecter**. L’application vous demande une fois si elle peut utiliser des serveurs gratuits appartenant à d’autres personnes.
3. Attendez le message **Vous êtes connecté** ou **Activé, sans serveur**, puis ouvrez le site.

[Comment se connecter, étape par étape](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Workbench VPN sur un téléphone : connecté, avec le pays et la vitesse" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN : la page Pays, des barres indiquent la vitesse de réponse" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN : la page Mon proxy avec le bouton Vérifier et se connecter" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. Choisissez **Test** et saisissez l’adresse d’un site à vérifier, ou laissez le champ vide.
2. Cliquez sur **Chercher**. L’application ne garde que les proxys qui ouvrent vraiment le site.
3. Cliquez sur **Copier**, ou donnez à votre programme une seule adresse : il changera lui-même de proxy.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Comment trouver des proxys, étape par étape](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html)

<a id="know"></a>

## À savoir avant de commencer

| You use | Qui voit les sites que vous ouvrez | Pour |
| --- | --- | --- |
| **Serveurs gratuits d’autres personnes**<br><sub>Gratuit</sub> | La personne qui gère le serveur. Avec un proxy gratuit ou sans serveur, votre fournisseur d’accès aussi | Les sites, les actualités et les vidéos. Pas les mots de passe ni la banque<br>**Never:** passwords and the bank |
| **Votre propre proxy**<br><sub>Le tarif du fournisseur</sub> | Le vendeur et votre fournisseur d’accès | L’usage quotidien, une adresse stable, un pays au choix<br>**Never:** passwords without HTTPS |
| **Votre propre serveur, pour les utilisateurs avertis**<br><sub>Location d’un petit serveur auprès d’un hébergeur</sub> | L’hébergeur voit les adresses et sait qui paie | L’usage quotidien, les e-mails, le travail et le partage avec votre famille<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Aucune solution ne fonctionne sur tous les réseaux. L’application en essaie plusieurs, mais parfois aucune ne marche.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- Les lois sur les VPN et les sites bloqués varient selon les pays. Renseignez-vous sur celles qui s’appliquent chez vous.

Pas de compte, de mesure d’utilisation ni de rapports de plantage automatiques. Vos liens et résultats restent sur votre ordinateur. Les sites, serveurs et proxys auxquels vous vous connectez voient vos requêtes. [Où sont enregistrées les données](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## Télécharger la version 4.0.0

<a id="check-the-file"></a>

<details>
<summary>Windows ou macOS vous avertit au sujet du fichier ? Comment le vérifier et l’ouvrir</summary>

Les versions 4.0.0 pour Mac et Windows n’ont pas de signature d’éditeur. Le système affiche donc un avertissement. Vérifiez d’abord que personne n’a remplacé le fichier : son empreinte SHA-256, composée de 64 caractères, doit correspondre à la ligne indiquée dans [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **N’ouvrez pas le fichier** si la somme de contrôle est absente ou différente. Une somme de contrôle identique ne confirme pas l’identité de l’éditeur.

Remplacez `FILE` par le nom du fichier :

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Que faire si votre système vous avertit, étape par étape](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. Quel est votre Mac ? **À propos de ce Mac**, dans le menu Apple, indique le type de puce ou de processeur. Vous faites une mise à jour ? [Enregistrez d’abord une copie de vos données](../program/storage.md#move-to-another-computer)<sup>EN</sup> : quittez l’application et copiez vous-même tout le dossier de données. La copie intégrée n’inclut pas vos liens VPN, vos serveurs personnels ni les proxys enregistrés.

</details>

| Système | Téléchargement |
| --- | --- |
| **Android** 10 ou plus récent (ARM64, la plupart des téléphones) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Trois façons de se connecter, sans notre application](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html) |
| **Windows** (x64, presque tous les PC) | [Programme d’installation](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Archive ZIP portable](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, puce Apple (M1 ou plus récente) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, processeur Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Tout système avec Python 3.11 ou plus récent | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Installation](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Tous les fichiers](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Code source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

GitHub ne s’ouvre pas chez quelqu’un ? [Transmettez-lui l’application sans internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.fr.html).

---

<a id="everything"></a>

# Tout ce que l’application peut faire

## Simple

| Function | <sub>Sur ordinateur</sub> | <sub>Sur un téléphone Android</sub> |
| --- | :---: | :---: |
| Ouvrir les sites bloqués avec un bouton | ✓ | ✓ |
| Choisir le pays | ✓ | ✓ |
| Vérifier la vitesse, la réputation de l’adresse et les fuites éventuelles hors du VPN | ✓ | ✓ |
| Se connecter avec votre propre proxy | ✓ | ✓ |
| Trouver une solution acceptée par les services d’IA | ✓ | ✓ |
| Trouver des proxys gratuits et les vérifier sur vos sites | ✓ | ✓ |
| Comprendre pourquoi un site ne s’ouvre pas | ✓ | ✓ |
| Laisser la banque en dehors du VPN | ✓ | ✓ |
| Se connecter uniquement par un serveur qui ouvre les sites voulus | ✓ | ✓ |
| Deux serveurs à la suite : aucun ne voit à la fois qui vous êtes et les sites visités | ✓ | ✓ |
| Écarter les serveurs qui falsifient les sites et leur cacher les pages non chiffrées | ✓ | ✓ |
| Bloquer les publicités et les traqueurs pendant la connexion | ✓ | ✓ |
| Vérifier si les jeux et les appels passent | ✓ | ✓ |
| Garder des serveurs de côté pour les réseaux qui n’ouvrent que les sites autorisés | ✓ | ✓ |
| Transmettre l’application sans internet | ✓ | ✓ |
| Se reconnecter après un redémarrage | ✓ | ✓ |
| Notre application sur un téléviseur Android TV ou Google TV | – | ✓ |
| Retrouver Telegram sans serveur | ✓ | – |
| Éviter les pays par lesquels vous ne souhaitez pas passer | ✓ | – |
| Connecter une console, un téléviseur ou un routeur | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Rétablir tous les réglages avant de désinstaller l’application | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>VPN sur votre ordinateur</b> · <b>19</b></summary>

- [Un bouton](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html). L’application cherche elle-même une solution : sans serveur, avec des serveurs gratuits ou avec des proxys gratuits vérifiés.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Votre propre proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.fr.html). Collez la ligne du vendeur et cliquez sur **Vérifier et se connecter**.
- [Si un serveur ne répond plus](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html), l’application passe au suivant qui fonctionne. Si vous avez autorisé les serveurs gratuits, elle peut en choisir un.
- [Tout l’ordinateur ou le navigateur](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.fr.html). Un interrupteur fait passer tous les programmes par le VPN. Sinon, celui-ci sert au navigateur et à la plupart des programmes.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Quels sites](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.fr.html). Tous, ceux de votre liste seulement, ou tous sauf ceux de votre liste, comme votre banque.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Toujours masquer mon adresse](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html). L’application écarte alors les solutions sans serveur. Sans **Tout l’ordinateur**, les appels du navigateur et de certains programmes peuvent quand même passer à côté du VPN.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Rester hors ligne si la connexion coupe](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.fr.html). Désactivé au départ. Les sites du navigateur attendent alors le VPN au lieu de s’ouvrir sans lui. Pour tous les programmes, activez aussi **Tout l’ordinateur**.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Se reconnecter après un redémarrage](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html) si vous cochez **Se connecter au démarrage de l’ordinateur**. Si **Tout l’ordinateur** est activé, cliquez vous-même sur **Se connecter** : le système demande l’autorisation à chaque fois.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.fr.html). Les messages passent sans serveur et sans compte ailleurs.
- [Pourquoi un site ne s’ouvre pas](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.fr.html). Saisissez son adresse pour obtenir une explication simple et un bouton qui peut aider.

</details>

<details>
<summary><b>Proxys</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Vos proxys, quel que soit leur format](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.fr.html). Collez une ligne, un tableau, un message du fournisseur ou un lien.
- [Un VPN par des proxys gratuits](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.fr.html). L’application ne se connecte que si vos sites s’ouvrent par le proxy.
- [Vérifications sur vos sites](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.fr.html). De vraies requêtes, répétées autant que vous le souhaitez, avec la réponse attendue.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Causes des échecs](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Chaque problème est expliqué : aucune réponse, mot de passe incorrect, refus du site, entre autres.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [Le même bouton sur votre téléphone](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html). Une application à part, sans ordinateur ni compte.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.fr.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html). Up to 30 that work now, by country. Copy them or connect through one.
- [Quelles applications utilisent le VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html). Vous pouvez laisser votre banque et d’autres applications en dehors.
- [Votre propre proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html). Collez la ligne du vendeur ou scannez un code.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [Un site ne s’ouvre pas ?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html) Le téléphone cherche lui-même la cause.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Partager avec un proche](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.fr.html). L’application passe d’un téléphone à l’autre, même sans internet.

</details>

<details>
<summary><b>iPhone, trois façons</b> · <b>3</b></summary>

- [Sans rien à vous](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html). L’ordinateur trouve des serveurs gratuits et fournit au téléphone une liste qui se renouvelle.
- [Sans aucune application](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html). L’iPhone se connecte à internet par votre ordinateur, sur le même Wi-Fi.
- [Avec votre propre proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html). Après avoir scanné un code affiché sur l’ordinateur, le téléphone fonctionne sans lui.

</details>

<details>
<summary><b>Services d’IA</b> · <b>2</b></summary>

- [Vérifier en vrai](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.fr.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney et Mistral : lesquels acceptent votre adresse et votre pays ?
- [Trouver une solution et se connecter](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.fr.html). Cochez les services voulus. L’application cherche une adresse qu’ils acceptent tous.

</details>

<details>
<summary><b>Réseaux qui n’ouvrent que les sites autorisés</b> · <b>2</b></summary>

- [Vérification](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.fr.html). Découvrez si votre réseau en fait partie. Pour l’instant, l’application ne connaît que les sites autorisés d’un seul pays. Le guide explique comment faire le test à la main.
- [Préparer une réserve](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.fr.html). Tant que le réseau est ouvert, l’application enregistre jusqu’à 200 serveurs actifs pour le jour où vous ne pourrez plus rien télécharger.

Personne ne peut garantir une solution sur ce type de réseau. Cela dépend de l’opérateur et de la région, et peut changer chaque jour.

</details>

<details>
<summary><b>Pour aider d’autres personnes</b> · <b>3</b></summary>

- [Transmettre l’application sans internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.fr.html). Sur une clé USB, par Wi-Fi ou avec des codes affichés à l’écran.
- [Avec un mot de passe](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.fr.html). Vous pouvez transmettre des serveurs fonctionnels dans un seul fichier protégé.
- [Connecter un téléphone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html) avec un code QR.

</details>

<details>
<summary><b>Confort et confidentialité</b> · <b>7</b></summary>

- 12 langues, un thème sombre et un thème clair.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [L’application se met à jour toute seule](../program/auto-update.md)<sup>EN</sup> depuis GitHub, après avoir vérifié le fichier. Sur Mac, la dernière étape reste à faire par vous ; Android peut aussi vous demander confirmation. Vous pouvez désactiver cette fonction.
- Sans compte et sans statistiques d’utilisation.
- [Vos liens et vos résultats restent sur votre ordinateur](../privacy.md)<sup>EN</sup>, dans un seul dossier avec les réglages.
- [Passer à un autre ordinateur](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.fr.html). Quittez l’application et copiez vous-même tout le dossier de données. La copie intégrée n’inclut pas vos liens VPN, vos serveurs personnels ni les proxys enregistrés.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.fr.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Pour les utilisateurs avertis

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Connecter votre propre serveur](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.fr.html). Liens et abonnements : VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard et AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Installer un serveur en une fois](https://davidvoitenko.github.io/proxy-workbench/start/own-server.fr.html). Louez-en un sous Debian ou Ubuntu. L’application montre chaque modification, puis l’installe.
- [Partager votre internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.fr.html). Un proche passe par votre ordinateur, avec une limite quotidienne que vous choisissez.
- [Votre serveur d’entrée](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.fr.html). Sept étapes, puis l’adresse est testée avant que vous payiez davantage.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Fonctionne avec le client en ligne de commande de Psiphon et son fichier de réglages, que vous devez fournir.
- [Quand plus rien ne passe](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Un tunnel via DNS ou un serveur pour les appels (TURN).
- [Aider des inconnus à accéder à Tor](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Votre ordinateur relaie du trafic chiffré aux heures que vous choisissez.
- [Indiquer ce qui fonctionne avec votre opérateur](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Un texte sans données personnelles, que vous relisez avant de le publier.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Sites qui doivent s’ouvrir](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html). Indiquez-en jusqu’à huit. L’application ne se connecte qu’avec une solution qui les ouvre tous.
- [Menu près de l’horloge](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html) sur Mac. Sous Windows, activez d’abord **Mode avancé**, puis **Fonctionnement → La couche d’arrière-plan → Afficher l’icône de la barre d’état système**, et cliquez sur **Appliquer**.
- [Un site sans serveur](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.fr.html). L’application envoie le nom du site par morceaux. Certains filtres ne le repèrent pas.
- [DNS chiffré](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. L’application demande l’adresse des sites par un canal protégé. Si personne ne répond, elle interroge votre réseau comme avant.
- [Une autre adresse](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Choisissez un autre serveur ou obtenez une nouvelle adresse pour votre modem, proxy mobile ou serveur cloud.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Fuite de votre adresse](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Vérifiez si un proxy transmet votre adresse au site.
- [Certificats falsifiés](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.fr.html). L’application écarte un proxy pris en flagrant délit de remplacement du certificat d’un site vérifié.
- [Historique](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Les vérifications précédentes restent disponibles pour voir quels proxys durent.
- [Programmation](../automation/schedule-cli.md)<sup>EN</sup>. L’application relance les vérifications aux heures choisies, même sur un serveur à la maison.
- [Comptes payants](../proxies/provider-adapters.md)<sup>EN</sup>. Importez votre liste depuis le fournisseur et comparez les offres sur vos propres sites.
- [Pour votre routeur à la maison](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html). Si le routeur refuse les nouvelles connexions, la recherche ralentit puis réessaie.

</details>

<details>
<summary><b>Une adresse pour vos programmes</b> · <b>7</b></summary>

- [Une seule adresse](https://davidvoitenko.github.io/proxy-workbench/start/one-address.fr.html), `127.0.0.1:8899`, avec un nom d’utilisateur et un mot de passe, accepte HTTP et SOCKS5 et utilise un proxy fonctionnel pour chaque connexion.
- [Changer automatiquement](../gateway/exit-rotation.md)<sup>EN</sup> en cas d’échec de la connexion ou toutes les quelques minutes, si vous activez cette option. Si un site en https:// refuse la connexion, cliquez sur **Changer maintenant** ou demandez-le depuis votre script.
- [Vos proxys et ceux que vous payez](../gateway/exit-rotation.md)<sup>EN</sup> sont aussi utilisés. Une limite quotidienne s’applique aux proxys payants.
- [Proxys mobiles](../gateway/exit-rotation.md)<sup>EN</sup>. L’application appelle le lien du fournisseur et attend la nouvelle adresse.
- [Garder la même adresse](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Un nom de session dans l’identifiant conserve le même proxy pendant la durée choisie.
- [Groupes](../gateway/group-ports.md)<sup>EN</sup>. Un port pour un pays, un autre pour une autre tâche.
- [Votre réseau local](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. D’autres appareils peuvent utiliser l’adresse avec un mot de passe.

</details>

<details>
<summary><b>Exporter</b> · <b>4</b></summary>

- [Fichiers](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, une liste pour proxychains, un fichier PAC ou votre propre format.
- [Navigateurs antidetect](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin et Kameleo.
- [Clash et sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Profils prêts pour ces clients.
- [Votre propre plage IPv6](../gateway/ipv6-prefix.md)<sup>EN</sup>. Un serveur loué devient un proxy avec une nouvelle adresse à chaque connexion.

</details>

<details>
<summary><b>Automatisation</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Lancez des vérifications et consultez les résultats en HTTP local.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Un serveur local pour les agents IA. Il ne fait que lire tant que vous n’autorisez pas davantage.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Nœuds communautaires `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Vérifications, API et passerelle sur un serveur ou un NAS.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- [Extension de navigateur](../automation/browser-extension.md)<sup>EN</sup> pour Chrome et Firefox. Des fichiers prêts à l’emploi existent aussi pour [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafana](../gateway/group-metrics.md)<sup>EN</sup> et [Crawlee](../automation/crawlee.md)<sup>EN</sup>.
- [Ligne de commande](../program/guide.md)<sup>EN</sup>. Presque tout fonctionne aussi dans un terminal : `proxy-workbench --help` avec le paquet Python, `proxy-workbench-cli --help` avec le programme d’installation Windows.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.fr.webp"><img src="../assets/screenshots/readme/proxies-light.fr.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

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

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.fr.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.fr.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## Guides selon vos besoins

Vous ne savez pas par où commencer ? [Quatre questions vous orientent vers la bonne page](https://davidvoitenko.github.io/proxy-workbench/start/choose.fr.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.fr.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.fr.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.fr.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.fr.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.fr.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.fr.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.fr.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Proxys :** [en trouver gratuitement](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.fr.html) · [se connecter par leur intermédiaire](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.fr.html) · [vérifier une liste](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.fr.html) · [une adresse pour un programme](https://davidvoitenko.github.io/proxy-workbench/start/one-address.fr.html) · [scripts, agents IA, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.fr.html)
- **Donner l’application à quelqu’un :** [sans internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.fr.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.fr.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.fr.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.fr.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.fr.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.fr.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.fr.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.fr.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.fr.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.fr.html)

[Guide d’utilisation](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Tous les documents](https://davidvoitenko.github.io/proxy-workbench/guides.fr.html) · [Site web](https://davidvoitenko.github.io/proxy-workbench/index.fr.html)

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

Dites-nous ce qui fonctionne ou non avec votre opérateur : [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), dans la langue de votre choix. Vous voulez contribuer au code ? Choisissez une [première tâche accessible](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) : les fichiers à modifier et la vérification à faire y sont indiqués. Les étapes sont dans [CONTRIBUTING.md](../contributing/CONTRIBUTING.fr.md).

Merci à toutes les personnes qui ont aidé :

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

## Pour les développeurs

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

Python 3.11 ou plus récent, interface web locale et application Android native. [Organisation et tests du code](../contributing/CONTRIBUTING.fr.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Feuille de route](../development/next.fr.md) · [Historique des versions](../../CHANGELOG.md)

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

## Licence

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
