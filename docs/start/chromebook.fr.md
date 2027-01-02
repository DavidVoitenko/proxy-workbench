---
layout: guide
lang: fr
title: "VPN sur un Chromebook : proxy ou application Android"
description: "Connectez un Chromebook via le proxy d’un téléphone ou d’un ordinateur, ou installez Workbench VPN via Linux et ADB sur un appareil non géré."
entrance: open
order: 3.6
---

# VPN sur un Chromebook : proxy ou application Android

[English](chromebook.md)

Vous voulez un VPN sur un Chromebook, mais ChromeOS n’installe pas les fichiers `.apk` simplement en les touchant comme sur un téléphone Android.

## Méthode la plus simple : le proxy d’un téléphone ou d’un ordinateur

Aucun réglage Linux ni mode développeur n’est nécessaire ([paramètres Wi-Fi ChromeOS](https://support.google.com/chromebook/answer/1047420)) :

1. Lancez le partage depuis un [téléphone Android](share-from-phone.fr.md) ou un [ordinateur](tv-console-router.fr.md) sur le même Wi-Fi (pas un réseau invité).
2. Sur le Chromebook, cliquez sur l’heure en bas à droite → Paramètres → Réseau → Wi-Fi → le nom de votre réseau.
3. Développez Proxy. Pour la configuration automatique, collez le lien complet `/proxy.pac` si l’écran de partage en propose un, puis passez à l’étape 5.
4. Pour la configuration manuelle, sélectionnez Utiliser le même proxy pour tous les protocoles. Saisissez l’**Adresse** et le **Port** affichés sur le téléphone Android ou l’ordinateur, en laissant l’identifiant et le mot de passe vides.
5. Ouvrez un site et touchez **Oui** sur le téléphone Android ou cliquez sur **Oui, autoriser** sur l’ordinateur.

Les applications qui ignorent le proxy peuvent exposer votre adresse. Rétablissez les réglages de proxy précédents lorsque vous avez terminé.

## Installer l’application Android via Linux et ADB

Sur un Chromebook personnel (non géré) qui prend en charge les [applications Android](https://support.google.com/chromebook/answer/7021273) et [Linux](https://support.google.com/chromebook/answer/9145439), vous pouvez installer Workbench VPN grâce au [débogage ADB](https://chromeos.dev/en/android-environment/deploying-apps) :

Avant d’activer ADB, sauvegardez vos fichiers locaux. Le désactiver plus tard peut nécessiter une réinitialisation d’usine (Powerwash).

1. Ouvrez Paramètres → Développeurs → Environnement de développement Linux et sélectionnez Activer.
2. Dans Environnement de développement Linux, ouvrez Développer des applications Android et activez le débogage ADB. Le Chromebook redémarre.
3. Téléchargez le `.apk` depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android) : choisissez `x86-64` pour les Chromebooks Intel/AMD, ou `ARM64` pour les Chromebooks ARM. Enregistrez-le dans Fichiers Linux.
4. Dans le terminal Linux, installez le paquet `adb` si nécessaire. Exécutez `adb connect arc`, confirmez la demande puis exécutez `adb install filename.apk`.
5. Ouvrez Workbench VPN depuis le lanceur, touchez **Commencer** puis **Se connecter**.

Les Chromebooks d’école ou d’entreprise bloquent souvent à la fois les modifications de proxy et ADB.

## Si ça n’a pas marché

- L’option ADB est absente ou grisée. Les Chromebooks gérés par une école ou un employeur désactivent ADB en local ; utilisez la méthode par proxy si elle est autorisée, ou un [routeur avec votre propre serveur](home-router.fr.md).
- L’application ne s’installe pas. Vérifiez que le fichier correspond au processeur (`x86-64` ou `ARM64`).
- Note de confidentialité. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque sur des serveurs gratuits d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
