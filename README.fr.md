<!-- Generated. Edit packaging/readme/fr.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Un portail de jardin ouvert, un chemin lumineux vers un globe, un ordinateur portable et un téléphone avec un grand bouton rond" width="100%"></picture>

# Proxy Workbench

**VPN et proxys gratuits dans une seule application. Un bouton, sans compte.**

Cliquez sur **Se connecter** : l’application cherche une solution qui fonctionne et se connecte toute seule. Les sites bloqués s’ouvrent ensuite dans votre navigateur.

Windows · macOS · Linux · Android · iPhone avec une application de l’App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=version&amp;color=0f9d6b" alt="version" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=downloads&amp;color=0f9d6b" alt="downloads" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=license&amp;message=MIT&amp;color=0f9d6b" alt="license" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <b>Français</b> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Télécharger la version 4.0.0

Prenez le premier fichier de votre ligne. Sous Windows et Mac, rien d’autre n’est à installer. À la première connexion, l’application télécharge elle-même un composant depuis GitHub, environ 20 Mo.

<details>
<summary>Windows ou macOS vous avertit au sujet du fichier ? Comment le vérifier et l’ouvrir</summary>

Les versions 4.0.0 pour Mac et Windows n’ont pas de signature d’éditeur. Le système affiche donc un avertissement. Vérifiez d’abord que personne n’a remplacé le fichier : son empreinte SHA-256, composée de 64 caractères, doit correspondre à la ligne indiquée dans [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **N’ouvrez pas le fichier** si la somme de contrôle est absente ou différente. Une somme de contrôle identique ne confirme pas l’identité de l’éditeur.

Remplacez `FILE` par le nom du fichier :

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Que faire si votre système vous avertit, étape par étape](docs/download-warnings.md#if-your-system-warns-about-a-download). Quel est votre Mac ? **À propos de ce Mac**, dans le menu Apple, indique le type de puce ou de processeur. Vous faites une mise à jour ? [Enregistrez d’abord une copie de vos données](docs/storage.md#move-to-another-computer) : quittez l’application et copiez vous-même tout le dossier de données. La copie intégrée n’inclut pas vos liens VPN, vos serveurs personnels ni les proxys enregistrés.

</details>

| Système | Téléchargement |
| --- | --- |
| **Windows** (x64, presque tous les PC) | [Programme d’installation](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Archive ZIP portable](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, puce Apple (M1 ou plus récente) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, processeur Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 ou plus récent (ARM64, la plupart des téléphones) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Trois façons de se connecter, sans notre application](docs/start/phone-iphone.fr.md) |
| Tout système avec Python 3.11 ou plus récent | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Installation](docs/manual.en.md#install) |

[Tous les fichiers](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Code source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

GitHub does not open for somebody? [Pass the app on without internet](docs/start/without-internet.fr.md).

<p align="center"><a href="docs/start/connect.fr.md"><img src="docs/assets/screenshots/open/connected.webp" alt="La page Internet indique que la connexion est établie, avec le pays et le grand bouton rond" width="76%"></a> <a href="docs/start/phone-android.fr.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Ouvrir des sites bloqués

Un VPN gratuit pour votre ordinateur et votre téléphone.

**1.** Ouvrez l’application et choisissez **Internet**.

**2.** Cliquez sur **Se connecter**. L’application vous demande une fois si elle peut utiliser des serveurs gratuits appartenant à d’autres personnes.

**3.** Attendez le message **Vous êtes connecté** ou **Activé, sans serveur**, puis ouvrez le site.

**[Comment se connecter, étape par étape →](docs/start/connect.fr.md)**

</td>

<td width="50%" valign="top">

### Trouver des proxys qui fonctionnent

Des adresses gratuites pour vos tests, scripts et programmes.

**1.** Choisissez **Test** et saisissez l’adresse d’un site à vérifier, ou laissez le champ vide.

**2.** Cliquez sur **Chercher**. L’application ne garde que les proxys qui ouvrent vraiment le site.

**3.** Cliquez sur **Copier**, ou donnez à votre programme une seule adresse : il changera lui-même de proxy.

**[Comment trouver des proxys, étape par étape →](docs/start/find-free-proxies.fr.md)**

</td>

</tr>
</table>

## Gratuit ou avec votre propre proxy ou serveur

L’application est gratuite dans tous les cas. Commencez avec un seul bouton. Pour avoir une adresse fixe, utilisez un proxy que vous avez acheté. Vous avez acheté un VPN ? Utilisez l’application de ce VPN.

|  | Serveurs gratuits d’autres personnes | Votre propre proxy | Votre propre serveur, pour les utilisateurs avertis |
| --- | --- | --- | --- |
| **Prix** | Gratuit | Le tarif du fournisseur | Location d’un petit serveur auprès d’un hébergeur |
| **Vitesse** | Variable. L’application choisit le plus rapide qu’elle trouve | Généralement stable, selon le fournisseur | Stable, personne d’autre ne le partage avec vous |
| **Qui voit les sites que vous ouvrez** | La personne qui gère le serveur. Avec un proxy gratuit ou sans serveur, votre fournisseur d’accès aussi | Le vendeur et votre fournisseur d’accès | L’hébergeur voit les adresses et sait qui paie |
| **Pour** | Les sites, les actualités et les vidéos. Pas les mots de passe ni la banque | L’usage quotidien, une adresse stable, un pays au choix | L’usage quotidien, les e-mails, le travail et le partage avec votre famille |
| **Pour commencer** | [Appuyez sur un bouton](docs/start/connect.fr.md) | [Collez la ligne du vendeur](docs/start/own-proxy.fr.md) | [Laissez l’application l’installer](docs/start/own-server.fr.md) |

## Tout ce que l’application peut faire

| What it can do | On the computer | On an Android phone |
| --- | --- | --- |
| Open blocked sites with one button | ✓ | ✓ |
| Choose the country | ✓ | ✓ |
| Connect through your own proxy | ✓ | ✓ |
| Leave the bank outside the VPN | ✓ | ✓ |
| Find out why a site does not open | ✓ | ✓ |
| Find a way that AI services accept | ✓ |  |
| Bring Telegram back without a server | ✓ |  |
| Keep a reserve of servers for networks where only approved sites open | ✓ | ✓ |
| Find free proxies and check them on your sites | ✓ |  |
| One address for programs, with changing proxies behind it | ✓ |  |
| Pass the app on without internet | ✓ | ✓ |
| Connect again after a restart | ✓ | ✓ |
| Update itself | ✓ | ✓ |
| API, MCP, n8n and Docker | ✓ |  |

### VPN sur votre ordinateur

- **[Un bouton](docs/start/connect.fr.md).** L’application cherche elle-même une solution : sans serveur, avec des serveurs gratuits ou avec des proxys gratuits vérifiés.
- **[Pays](docs/start/connect.fr.md).** Le plus rapide ou celui que vous choisissez dans la liste.
- **[Votre propre proxy](docs/start/own-proxy.fr.md).** Collez la ligne du vendeur et cliquez sur **Vérifier et se connecter**.
- **[Si un serveur ne répond plus](docs/start/connect.fr.md),** l’application passe au suivant qui fonctionne.
- **[Tout l’ordinateur ou seulement le navigateur](docs/start/whole-computer.fr.md).** Vous choisissez les programmes qui utilisent le VPN.
- **[Quels sites](docs/start/whole-computer.fr.md).** Tous, ceux de votre liste seulement, ou tous sauf ceux de votre liste, comme votre banque.
- **[Sites qui doivent s’ouvrir](docs/start/connect.fr.md).** Indiquez-en jusqu’à huit. L’application ne se connecte qu’avec une solution qui les ouvre tous.
- **[Masquer mon adresse](docs/start/connect.fr.md).** L’application écarte alors toutes les solutions qui laisseraient les sites voir votre adresse.
- **[Rester hors ligne si la connexion coupe](docs/start/whole-computer.fr.md).** Désactivé au départ. Les sites du navigateur attendent alors le VPN au lieu de s’ouvrir sans lui. Pour tous les programmes, activez aussi **Tout l’ordinateur**.
- **[Se reconnecter après un redémarrage](docs/start/connect.fr.md)** si vous cochez **Se connecter au démarrage de l’ordinateur**. Si **Tout l’ordinateur** est activé, cliquez vous-même sur **Se connecter** : le système demande l’autorisation à chaque fois.
- **[Menu près de l’horloge](docs/start/connect.fr.md)** sur Mac. Sous Windows, activez d’abord **Mode avancé**, puis **Fonctionnement → La couche d’arrière-plan → Afficher l’icône de la barre d’état système**, et cliquez sur **Appliquer**.
- **[Un site sans serveur](docs/start/site-does-not-open.fr.md).** L’application envoie le nom du site par morceaux. Certains filtres ne le repèrent pas.
- **[Telegram](docs/start/telegram.fr.md).** Les messages passent sans serveur et sans compte ailleurs.
- **[DNS chiffré](docs/manual.en.md#open).** Le réseau ne peut ni lire ni falsifier les adresses des sites que vous recherchez.
- **[Une autre adresse](docs/manual.en.md#open).** Choisissez un autre serveur ou obtenez une nouvelle adresse pour votre modem, proxy mobile ou serveur cloud.
- **[Pourquoi un site ne s’ouvre pas](docs/start/site-does-not-open.fr.md).** Saisissez son adresse pour obtenir une explication simple et un bouton qui peut aider.

### Android

- **[Le même bouton sur votre téléphone](docs/start/phone-android.fr.md).** Une application à part, sans ordinateur ni compte.
- **[Pays](docs/start/phone-android.fr.md).** Le plus rapide ou celui que vous choisissez.
- **[Quelles applications utilisent le VPN](docs/start/phone-android.fr.md).** Vous pouvez laisser votre banque et d’autres applications en dehors.
- **[Votre propre proxy](docs/start/phone-android.fr.md).** Collez la ligne du vendeur ou scannez un code.
- **[Un site ne s’ouvre pas ?](docs/start/phone-android.fr.md)** Le téléphone cherche lui-même la cause.
- **[Partager avec un proche](docs/start/without-internet.fr.md).** L’application passe d’un téléphone à l’autre, même sans internet.

L’application est récente et n’a pas encore été testée sur un vrai téléphone.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: the page Countries, bars show how fast each one answers" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: the page My own proxy with the button Check and connect" width="30%"></p>

### iPhone, trois façons

- **[Sans rien à vous](docs/start/phone-iphone.fr.md).** L’ordinateur trouve des serveurs gratuits et fournit au téléphone une liste qui se renouvelle.
- **[Sans aucune application](docs/start/phone-iphone.fr.md).** L’iPhone se connecte à internet par votre ordinateur, sur le même Wi-Fi.
- **[Avec votre propre proxy](docs/start/phone-iphone.fr.md).** Après avoir scanné un code affiché sur l’ordinateur, le téléphone fonctionne sans lui.

Ces méthodes n’ont pas été testées sur un vrai iPhone.

### Services d’IA

- **[Vérifier en vrai](docs/start/ai-services.fr.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney et Mistral : lesquels acceptent votre adresse et votre pays ?
- **[Trouver une solution et se connecter](docs/start/ai-services.fr.md).** Cochez les services voulus. L’application cherche une adresse qu’ils acceptent tous.

### Réseaux qui n’ouvrent que les sites autorisés

- **[Vérification](docs/start/allowed-sites-only.fr.md).** Découvrez si votre réseau en fait partie. Pour l’instant, l’application ne connaît que les sites autorisés d’un seul pays. Le guide explique comment faire le test à la main.
- **[Préparer une réserve](docs/start/allowed-sites-only.fr.md).** Tant que le réseau est ouvert, l’application enregistre jusqu’à 200 serveurs actifs pour le jour où vous ne pourrez plus rien télécharger.

Personne ne peut garantir une solution sur ce type de réseau. Cela dépend de l’opérateur et de la région, et peut changer chaque jour.

### Pour aider d’autres personnes

- **[Transmettre l’application sans internet](docs/start/without-internet.fr.md).** Sur une clé USB, par Wi-Fi ou avec des codes affichés à l’écran.
- **[Avec un mot de passe](docs/start/without-internet.fr.md).** Vous pouvez transmettre des serveurs fonctionnels dans un seul fichier protégé.
- **[Connecter un téléphone](docs/start/phone-iphone.fr.md)** avec un code QR.

### Proxys

- **[Listes gratuites](docs/start/find-free-proxies.fr.md).** 112 listes publiques sont activées d’emblée. Vous pouvez en ajouter.
- **[Vos proxys, quel que soit leur format](docs/start/own-proxy.fr.md).** Collez une ligne, un tableau, un message du fournisseur ou un lien.
- **[Un VPN par des proxys gratuits](docs/start/free-proxies-vpn.fr.md).** L’application ne se connecte que si vos sites s’ouvrent par le proxy.
- **[Vérifications sur vos sites](docs/start/check-my-list.fr.md).** De vraies requêtes, répétées autant que vous le souhaitez, avec la réponse attendue.
- **[Pays, vitesse et temps de réponse](docs/speed-test.md)** de chaque proxy.
- **[Fuite de votre adresse](docs/manual.en.md#check).** Vérifiez si un proxy transmet votre adresse au site.
- **[Certificats falsifiés](docs/start/free-proxies-vpn.fr.md).** L’application écarte les proxys qui remplacent le certificat d’un site.
- **[Causes des échecs](docs/manual.en.md#check).** Chaque problème est expliqué : aucune réponse, mot de passe incorrect, refus du site, entre autres.
- **[Historique](docs/manual.en.md#check).** Les vérifications précédentes restent disponibles pour voir quels proxys durent.
- **[Programmation](docs/schedule-cli.md).** L’application relance les vérifications aux heures choisies, même sur un serveur à la maison.
- **[Comptes payants](docs/provider-adapters.md).** Importez votre liste depuis le fournisseur et comparez les offres sur vos propres sites.
- **[Pour votre routeur à la maison](docs/start/find-free-proxies.fr.md).** Si le routeur refuse les nouvelles connexions, la recherche ralentit puis réessaie.

<a href="docs/start/find-free-proxies.fr.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="L’application a trouvé des proxys fonctionnels et affiche le bouton Copier" width="100%"></a>

### Une adresse pour vos programmes

- **[Une seule adresse](docs/start/one-address.fr.md),** `127.0.0.1:8899`, avec un nom d’utilisateur et un mot de passe, accepte HTTP et SOCKS5 et utilise un proxy fonctionnel pour chaque connexion.
- **[Changer automatiquement](docs/exit-rotation.md)** en cas d’échec de la connexion ou toutes les quelques minutes, si vous activez cette option. Si un site en https:// refuse la connexion, cliquez sur **Changer maintenant** ou demandez-le depuis votre script.
- **[Vos proxys et ceux que vous payez](docs/exit-rotation.md)** sont aussi utilisés. Une limite quotidienne s’applique aux proxys payants.
- **[Proxys mobiles](docs/exit-rotation.md).** L’application appelle le lien du fournisseur et attend la nouvelle adresse.
- **[Garder la même adresse](docs/manual.en.md#gateway).** Un nom de session dans l’identifiant conserve le même proxy pendant la durée choisie.
- **[Groupes](docs/group-ports.md).** Un port pour un pays, un autre pour une autre tâche.
- **[Votre réseau local](docs/manual.en.md#gateway).** D’autres appareils peuvent utiliser l’adresse avec un mot de passe.

### Exporter

- **[Fichiers](docs/manual.en.md#export).** TXT, CSV, JSON, une liste pour proxychains, un fichier PAC ou votre propre format.
- **[Navigateurs antidetect](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin et Kameleo.
- **[Clash et sing-box](docs/manual.en.md#export).** Profils prêts pour ces clients.
- **[Votre propre plage IPv6](docs/ipv6-prefix.md).** Un serveur loué devient un proxy avec une nouvelle adresse à chaque connexion.

### Automatisation

- **[API](docs/api.md).** Lancez des vérifications et consultez les résultats en HTTP local.
- **[MCP](docs/mcp-status.md).** Un serveur local pour les agents IA. Il ne fait que lire tant que vous n’autorisez pas davantage.
- **[n8n](docs/n8n.md).** Nœuds communautaires `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Vérifications, API et passerelle sur un serveur ou un NAS.
- **[Browser extension](docs/browser-extension.md)** for Chrome and Firefox. There are ready files for [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) and [Crawlee](docs/crawlee.md) too.
- **[Ligne de commande](docs/guide.md).** Presque tout fonctionne aussi dans un terminal : `proxy-workbench --help` avec le paquet Python, `proxy-workbench-cli --help` avec le programme d’installation Windows.

### Confort et confidentialité

- **12 langues,** un thème sombre et un thème clair.
- **[The app updates itself](docs/auto-update.md)** from GitHub and checks the file first. On a Mac the last step is yours, and Android may ask you to confirm. You can turn this off.
- **Sans compte** et sans statistiques d’utilisation.
- **[Tout reste chez vous](docs/privacy.md).** Liens, réglages et résultats sont dans un seul dossier sur votre ordinateur.
- **[Passer à un autre ordinateur](docs/start/new-computer.md).** Quittez l’application et copiez vous-même tout le dossier de données. La copie intégrée n’inclut pas vos liens VPN, vos serveurs personnels ni les proxys enregistrés.

### Pour les utilisateurs avertis

- **[Connecter votre propre serveur](docs/start/i-have-a-key.fr.md).** Liens et abonnements : VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard et AmneziaWG.
- **[Installer un serveur en une fois](docs/start/own-server.fr.md).** Louez-en un sous Debian ou Ubuntu. L’application montre chaque modification, puis l’installe.
- **[Partager votre internet](docs/start/help-relatives.fr.md).** Un proche passe par votre ordinateur, avec une limite quotidienne que vous choisissez.
- **[Votre serveur d’entrée](docs/start/own-entry-server.fr.md).** Sept étapes, puis l’adresse est testée avant que vous payiez davantage.
- **[Tor](docs/start/connect.fr.md).** Tor Browser doit être installé sur votre ordinateur. Des passerelles sont prévues pour les réseaux qui bloquent Tor.
- **[Cloudflare WARP](docs/start/connect.fr.md).** L’application obtient un lien gratuit après votre acceptation des conditions de Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Fonctionne avec le client en ligne de commande de Psiphon et son fichier de réglages, que vous devez fournir.
- **[Quand plus rien ne passe](docs/manual.en.md#open).** Un tunnel via DNS ou un serveur pour les appels (TURN).
- **[Aider des inconnus à accéder à Tor](docs/manual.en.md#open).** Votre ordinateur relaie du trafic chiffré aux heures que vous choisissez.
- **[Indiquer ce qui fonctionne avec votre opérateur](docs/manual.en.md#open).** Un texte sans données personnelles, que vous relisez avant de le publier.

Vous n’avez besoin de rien de tout cela pour commencer. Essayez d’abord le bouton unique.

## Guides selon vos besoins

Vous ne savez pas par où commencer ? [Quatre questions vous orientent vers la bonne page](docs/start/choose.fr.md).

- **Ouvrir des sites :** [sur cet ordinateur](docs/start/connect.fr.md) · [sur Android](docs/start/phone-android.fr.md) · [sur iPhone](docs/start/phone-iphone.fr.md) · [avec mon propre proxy](docs/start/own-proxy.fr.md) · [services d’IA](docs/start/ai-services.fr.md) · [Telegram](docs/start/telegram.fr.md) · [pour tout l’ordinateur](docs/start/whole-computer.fr.md)
- **Proxys :** [en trouver gratuitement](docs/start/find-free-proxies.fr.md) · [se connecter par leur intermédiaire](docs/start/free-proxies-vpn.fr.md) · [vérifier une liste](docs/start/check-my-list.fr.md) · [une adresse pour un programme](docs/start/one-address.fr.md) · [scripts, agents IA, n8n](docs/start/api-mcp-n8n.fr.md)
- **Donner l’application à quelqu’un :** [sans internet](docs/start/without-internet.fr.md)
- **Trouble:** [it does not work](docs/start/it-does-not-work.fr.md) · [a site does not open](docs/start/site-does-not-open.fr.md) · [only a few sites open](docs/start/allowed-sites-only.fr.md) · [move to a new computer](docs/start/new-computer.md) · [remove the app](docs/start/remove-the-app.md)
- **Pour les utilisateurs avertis :** [votre propre serveur](docs/start/i-have-a-key.fr.md) · [un nouveau serveur](docs/start/own-server.fr.md) · [votre propre serveur d’entrée](docs/start/own-entry-server.fr.md) · [partager votre internet](docs/start/help-relatives.fr.md)

[Guide d’utilisation](docs/manual.en.md) · [Tous les documents](https://davidvoitenko.github.io/proxy-workbench/guides.fr.html) · [Site web](https://davidvoitenko.github.io/proxy-workbench/)

## À savoir avant de commencer

- Aucune solution ne fonctionne sur tous les réseaux. L’application en essaie plusieurs, mais parfois aucune ne marche.
- Le projet n’a pas ses propres serveurs et ne vend rien. Les serveurs et proxys gratuits appartiennent à d’autres personnes : n’y saisissez pas de mots de passe et n’ouvrez pas votre banque par leur intermédiaire.
- Un VPN cache votre adresse aux sites, pas à la personne qui gère le serveur.
- Une vérification réussie ne vaut que pour ce site, à cet instant.
- Les lois sur les VPN et les sites bloqués varient selon les pays. Renseignez-vous sur celles qui s’appliquent chez vous.
- The Android app was tested in an emulator with Android 10 and 14 and connected on one real phone. Nobody has tried it yet in a network with real blocking.
- Le VPN a été testé avec un vrai composant, un vrai serveur Ubuntu et le vrai réseau Tor. Il n’a pas encore été essayé sur un téléphone réel ni sur un réseau avec de vrais blocages. [Ce qui a été testé](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Confidentialité

Pas de compte, de mesure d’utilisation ni de rapports de plantage automatiques. Vos liens et résultats restent sur votre ordinateur.<br>
Les sites, serveurs et proxys auxquels vous vous connectez voient vos requêtes. [Où sont enregistrées les données](docs/privacy.md)

## Pour les développeurs

Python 3.11 ou plus récent, interface web locale et application Android native. [Organisation et tests du code](CONTRIBUTING.fr.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Feuille de route](docs/next.fr.md) · [Historique des versions](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Comment aider

Did the app help you? Put a star at the top of this page: that way other people find it too.

Dites-nous ce qui fonctionne ou non avec votre opérateur : [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), dans la langue de votre choix. Vous voulez contribuer au code ? Choisissez une [première tâche accessible](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) : les fichiers à modifier et la vérification à faire y sont indiqués. Les étapes sont dans [CONTRIBUTING.md](CONTRIBUTING.fr.md).

Merci à toutes les personnes qui ont aidé :

[![Contributeurs](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licence

[MIT](LICENSE). L’application Android a sa propre licence, [GPL-3.0](native/android-vpn/LICENSE).
