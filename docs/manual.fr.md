---
layout: manual
lang: fr
title: "Premiers pas avec Proxy Workbench"
description: "Installez l’application, vérifiez une première liste, connectez la passerelle locale et exportez les proxys qui fonctionnent. Guide abrégé en français."
back_to_top: "Haut de page"
all_guides: "Tous les guides"
---

# Premiers pas avec Proxy Workbench

*Français · Version abrégée du [manuel complet en anglais](manual.en.md). En cas de divergence, la version anglaise fait foi.*

[Installation](#install) · [Première vérification](#check) · [Passerelle](#gateway) · [Export](#export) · [Dépannage](#help)

<a id="install"></a>

## Installer Proxy Workbench

> **Ces programmes d’installation ne sont pas signés.** Comparez le SHA-256 avec une valeur fiable pour le même fichier. S’il diffère ou n’est pas disponible, n’ouvrez pas le fichier. [Avertissements au téléchargement](download-warnings.fr.md). Une somme de contrôle ne prouve pas l’identité de l’éditeur.

- **Mac avec puce de la série M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Programme d’installation](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portable](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Wheel Python](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Archive complète des sources](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Sauvegardez votre espace de travail avant l’installation. Sous Windows 11 ARM64, l’icône de la zone de notification peut être absente à l’ouverture de session. Appuyez sur **Alt+Tab** pour sélectionner la fenêtre de Proxy Workbench ou relancez l’application.

**Installer le wheel.** Après avoir vérifié le SHA-256, activez un environnement virtuel Python 3.11+. Exécutez ces commandes dans le dossier de téléchargement.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

Sous Linux, ou sur un autre ordinateur équipé de Python 3.11+, de Git et de pipx, installez les sources depuis le tag de la version et lancez l’application de bureau.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Si l’exécutable est introuvable après l’installation, exécutez `pipx ensurepath`, puis ouvrez un nouveau terminal. Dans une copie existante du dépôt, utilisez `Start.bat`, `Start.command` ou `./run.sh`.

<a id="check"></a>

## Première vérification

1. Utilisez une liste que vous contrôlez. Dans **Sources**, ajoutez une adresse sans mot de passe. Pour les comptes avec identifiants, utilisez **Mes proxys** dans une [copie du dépôt](personal.md).
2. Dans **Recherche**, choisissez une page HTTPS que vous avez le droit de vérifier. Sélectionnez le code d’état attendu. Si la page peut renvoyer une erreur avec un code HTTP 200, exigez aussi un court fragment de texte qui n’apparaît que dans une réponse réussie.
3. Lancez la vérification. Ouvrez **Résultats → À jour** et dépliez une réponse. Assurez-vous que le service a répondu comme prévu. Une connexion réussie ne suffit pas à elle seule.
4. Copiez un proxy retenu ou exportez-le. Si la liste est courte, examinez les échecs et le filtre par pays avant de lancer d’autres vérifications.

![Tableau de résultats avec les états et la latence](assets/screenshots/results-dark.png)

Pour vérifier en ligne de commande une liste locale sans identifiants, remplacez le nom de fichier et l’URL par les vôtres. La commande crée un dossier de données distinct.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Connecter une application

Ouvrez **Passerelle**, démarrez le service d’écoute local et copiez l’adresse affichée. Saisissez-la dans les réglages de proxy de votre application. Les valeurs habituelles sont `http://127.0.0.1:8899` et `socks5h://127.0.0.1:8899`. Utilisez le port réellement affiché dans l’application. Laissez l’accès depuis le réseau local désactivé, sauf si vous voulez expressément partager l’accès.

Testez votre propre page depuis cette application. Si un navigateur ne parvient pas à se connecter, vérifiez que la passerelle dispose d’au moins un proxy retenu à jour et qu’elle est toujours en cours d’exécution. Rétablissez l’ancien réglage de proxy du navigateur lorsque vous arrêtez le service d’écoute. Ne faites passer le trafic sensible que par des points de terminaison de confiance.

<a id="export"></a>

## Exporter les résultats

Dans **Résultats**, appliquez d’abord les filtres et contrôlez le nombre de proxys. Choisissez TXT pour une adresse par ligne, CSV pour un tableau ou JSON pour un autre programme. Les fichiers exportés sont des instantanés. Contrôlez de nouveau leur fraîcheur avant d’utiliser un ancien fichier. Ne publiez pas d’identifiants, de listes privées ni de rapports de diagnostic dans les issues publiques.

Pour exporter de nouveau des mesures existantes sans nouvelle vérification, utilisez le même répertoire que précédemment.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Dépannage

### La progression se bloque pendant la mesure du débit

Laissez l’URL de mesure du débit vide lors du premier passage. Ne mesurez qu’une petite sélection, avec un fichier qui vous appartient. Dans une copie du dépôt, limitez à la fois le nombre d’octets et la durée totale du téléchargement, par exemple `--speedtest-bytes 5000000 --speedtest-timeout 12`. Le minuteur couvre l’intégralité du téléchargement, y compris lorsque le transfert est lent mais continu. [Limites de la mesure du débit](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Aucun résultat à jour n’apparaît

Vérifiez la cible d’origine, la réponse attendue, l’heure de la dernière vérification et le profil sélectionné. Si la cible renvoie 429 ou 503, respectez le délai indiqué. Si la connexion n’échoue que pour un seul compte, vérifiez ce compte et sa date d’expiration dans son stockage privé. [Messages d’erreur](error-messages.md) · [Guide détaillé](guide.md)

Sections disponibles uniquement en anglais : [API locale](manual.en.md#api) · [questions fréquentes](manual.en.md#faq) · [options avancées de chaque section](manual.en.md)
