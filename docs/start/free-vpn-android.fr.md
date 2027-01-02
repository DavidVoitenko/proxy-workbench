---
layout: guide
lang: fr
title: "VPN gratuit pour Android sans inscription"
description: "Installez Workbench VPN sur Android 8 ou plus récent sans compte, sans pub et avec un minimum d’autorisations, directement depuis un fichier APK."
entrance: open
order: 63
---

# VPN gratuit pour Android sans inscription

[English](free-vpn-android.md)

**Workbench VPN** est une application gratuite et open source (GPL-3.0) pour les téléphones et tablettes Android 8 ou plus récents. Elle ne demande aucun compte, n’affiche aucune publicité, ne nécessite pas d’ordinateur et se connecte d’un simple appui.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment installer et se connecter sur Android

1. Sur votre téléphone, ouvrez la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android) et téléchargez le fichier `.apk`. `ARM64` convient à presque tous les téléphones récents ; les appareils plus anciens et certaines box TV ont besoin de `ARMv7`.
2. Ouvrez le fichier. Autorisez votre navigateur à installer des applications quand Android le demande, puis touchez **Installer**.
3. Lancez **Workbench VPN**, touchez **Commencer**, puis **Se connecter**. Lisez la note sur les serveurs gratuits et choisissez **Compris, se connecter** ou **Sans serveurs gérés par des inconnus**.
4. Confirmez la demande VPN d’Android. Dès que **Connecté** s’affiche, ouvrez le site ou l’application dont vous avez besoin.
5. Ensuite, ouvrez les paramètres Android, recherchez « applications inconnues » et désactivez l’autorisation d’installation pour votre navigateur.

Guide complet avec **Pays**, **Pour quoi faire** (Vidéo, Appels, Jeux, IA), les protections **Cloisonnée** et **Double**, et **Partager le VPN** : [guide du téléphone Android](phone-android.fr.md). Les serveurs gratuits appartiennent à des inconnus : évitez d’ouvrir votre banque ou de saisir des mots de passe via ces serveurs ([Est-ce sûr ?](is-it-safe.fr.md)).

## Pourquoi l’application est-elle en APK et non sur Google Play ?

L’application est publiée sur GitHub Releases sous forme d’APK signé avec des sommes de contrôle SHA-256, sans compte de boutique ni publicité. Téléchargez-la uniquement depuis la page de téléchargement du projet, jamais depuis des discussions. Si Android exige la vérification du développeur pour les applications non vérifiées, vous pouvez aussi [l’installer par câble USB](phone-android.fr.md#by-cable).

## Quelle version d’Android et quelles autorisations sont nécessaires ?

Il faut Android 8 ou plus récent. Elle demande uniquement l’autorisation VPN, l’accès à l’appareil photo quand vous scannez un code QR et l’autorisation d’installer ses propres mises à jour. Elle ne demande jamais les contacts, la position, les fichiers ni les messages ([autorisations expliquées](android-permissions.fr.md)).

## Comment garder mon application bancaire hors du VPN ?

Ouvrez **Plus → Applications utilisant le VPN** et désactivez votre application bancaire dans la liste. Vous pouvez aussi chercher des applications par leur nom et garder Android Auto, SMS/RCS ou les appels Wi-Fi hors du VPN.

## Si ça n’a pas marché

- **Samsung bloque l’installation.** Désactivez **Auto Blocker** (Bloqueur automatique) dans **Paramètres → Sécurité et confidentialité** pendant l’installation, puis réactivez-le.
- **« Un problème est survenu lors de l’analyse du package. »** Vérifiez **Paramètres → À propos du téléphone** : Android 8 ou plus récent est requis. Les téléphones plus anciens peuvent utiliser un VPN partagé depuis un ordinateur ([détails](tv-console-router.fr.md)).
- **« L’application n’est pas installée, car elle n’est pas compatible avec votre téléphone. »** Essayez l’APK `ARMv7` sur la page de téléchargement (ou `x86-64` pour un Chromebook ou un émulateur).
- **Un autre VPN est actif.** Android autorise un seul VPN à la fois. Déconnectez d’abord l’autre application.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
