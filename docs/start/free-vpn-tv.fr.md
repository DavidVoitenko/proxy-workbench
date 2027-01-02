---
layout: guide
lang: fr
title: "VPN gratuit pour Smart TV et box TV"
description: "Installez Workbench VPN directement sur Android TV, Google TV et Fire TV (Fire OS 7+), ou découvrez les autres solutions pour Samsung, LG et Apple TV."
entrance: open
order: 65
---

# VPN gratuit pour Smart TV et box TV

[English](free-vpn-tv.md)

Sur Android TV, Google TV (Android 8+) et Fire TV (Fire OS 7+), vous pouvez installer **Workbench VPN** directement sur la télé, gratuitement et sans compte. Sur Samsung (Tizen), LG (webOS), Apple TV (tvOS) et Roku, notre application ne peut pas s’installer : utilisez un câble HDMI ou la recopie d’écran, un routeur ou une autre solution ci-dessous.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment installer sur Android TV, Google TV ou Fire TV

1. Vérifiez le système de votre téléviseur dans **Paramètres → À propos** ([guide par marque](tv-brands.fr.md)). Il faut Android 8 ou plus récent, ou Fire OS 7 ou plus récent ([guide Fire TV](fire-tv.fr.md)).
2. Placez l’APK (`android-arm64.apk`, ou `android-armv7.apk` s’il est refusé) sur la télé via un navigateur TV ou Downloader depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html), par clé USB ou avec **Partager par Wi-Fi** depuis un téléphone Android ([détails](android-tv.fr.md)).
3. Débloquez les options pour les développeurs (appuyez 7 fois sur OK sur le numéro de build ou le nom de l’appareil) et autorisez l’installation d’applications inconnues pour votre navigateur, Downloader ou gestionnaire de fichiers.
4. Installez et ouvrez **Workbench VPN**. La sélection est placée sur **Se connecter** : appuyez sur **OK**, choisissez **Compris, se connecter** ou **Sans serveurs gérés par des inconnus**, et confirmez la demande VPN d’Android.
5. Désactivez ensuite l’autorisation d’installer des applications inconnues. Utilisez **Plus → Activer automatiquement** si vous voulez que le VPN soit toujours actif après un redémarrage.

Les serveurs gratuits sont gérés par des inconnus et peuvent couper pendant une vidéo : ne vous connectez pas à des comptes sensibles via ces serveurs ([Est-ce sûr ?](is-it-safe.fr.md)). Pour regarder vos vidéos de façon stable au quotidien, [votre propre serveur](own-server.fr.md) fonctionne mieux.

## Puis-je installer l’application sur Samsung, LG ou Apple TV ?

Non. Les modèles grand public Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA et Titan OS ne peuvent pas exécuter d’APK Android. Utilisez un câble HDMI ou la recopie d’écran complète depuis un ordinateur, un routeur avec [votre propre serveur](tv-console-router.fr.md), la [passerelle domestique](home-gateway.fr.md) Linux, ou un VPN gratuit de l’App Store sur tvOS 17+ ([Samsung et LG](tv-samsung-lg.fr.md), [Apple TV](apple-tv.fr.md)).

## Quel fichier APK convient à ma box TV ?

Essayez d’abord `android-arm64.apk`. Si la télé ou la box le refuse pour incompatibilité, installez `android-armv7.apk` depuis la même [page de téléchargement](https://proxyworkbench.com/download.fr.html#android).

## Diffuser une vidéo depuis un téléphone utilise-t-il le VPN du téléphone ?

En général non. Le bouton Cast ou AirPlay d’un lecteur vidéo demande à la télé de charger la vidéo directement, en contournant le VPN du téléphone. Recopiez tout l’écran ou branchez un ordinateur en HDMI (certains services payants bloquent la recopie d’écran).

## Si ça n’a pas marché

- **L’APK ne s’installe pas.** Vérifiez Android 8 ou plus récent et essayez `android-armv7.apk`.
- **Aucune demande VPN d’Android n’apparaît.** Certaines box TV suppriment la fenêtre VPN du système. Utilisez un câble HDMI ou un routeur.
- **La télé n’a plus internet après l’arrêt du partage de proxy manuel.** Désactivez le proxy manuel dans les réglages réseau du téléviseur.
- **La vidéo met du temps à charger ou s’arrête sur les serveurs gratuits.** Changez de pays ou utilisez [votre propre serveur](own-server.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
