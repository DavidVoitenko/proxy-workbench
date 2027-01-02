---
layout: guide
lang: fr
title: "Roblox ne s’ouvre pas ou se déconnecte"
description: "Connectez Roblox sur un ordinateur ou un téléphone Android, et découvrez ce que disent les règles de Roblox sur les VPN."
entrance: open
order: 21
---

# Roblox ne s’ouvre pas ou se déconnecte

[English](roblox.md)

Roblox ne s’ouvre pas, ne charge pas les jeux ou se déconnecte sur votre réseau.

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Se connecter** et attendez **Vous êtes connecté**.
3. Ouvrez **Toutes les méthodes et réglages** et activez **Tout l’ordinateur** (Roblox est une application distincte, pas seulement un navigateur ; voir [Choisir ce qui passe par le VPN](whole-computer.fr.md)).
4. Si Roblox a besoin d’un autre pays, cliquez sur **Pays** et choisissez-en un ([Choisir un pays](choose-country.fr.md)).
5. Lancez Roblox et essayez de rejoindre un jeu.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md) et touchez **Se connecter**. Vérifiez qu’il se connecte via un serveur, et non **Sans serveur**.
2. Touchez **Plus**, puis **Jeux et appels**, et touchez **Trouver un serveur pour les jeux** (ou choisissez **Usage : tout** → **Jeux** sur l’écran d’accueil).
3. Si vous acceptez que les applications non cochées se connectent directement et montrent votre adresse aux sites, sélectionnez Roblox sous **Seul le jeu utilise le VPN**. Vérifiez les autres choix et touchez **Reconnecter** si le bouton apparaît.

## Ce que disent les règles de Roblox

Roblox détecte automatiquement l’emplacement de votre compte à partir des signaux de l’appareil, y compris votre adresse IP ([emplacement du compte Roblox](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)). Avant de vous connecter, lisez les [conditions d’utilisation de Roblox](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use) et les [normes de la communauté](https://about.roblox.com/community-standards), car des changements rapides d’emplacement peuvent déclencher des contrôles de sécurité ou des restrictions de compte. Les serveurs gratuits sont gérés par des inconnus : ne saisissez ni mots de passe ni données de paiement sur ces serveurs ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- Latence élevée ou déconnexions. Un VPN fait rarement baisser le ping : il aide quand le jeu est bloqué. Cliquez sur **Autre serveur**. Les serveurs gratuits changent souvent : [votre propre serveur](own-server.fr.md) ou [votre propre proxy](own-proxy.fr.md) est plus stable.
- L’application affiche « Activé, sans serveur ». Choisissez un pays sous **Pays**, ou activez **Toujours masquer mon adresse** pour que l’application ignore les méthodes sans serveur.
- Seul le navigateur utilise le VPN. Vérifiez que **Tout l’ordinateur** est activé et que vous avez accepté la demande d’autorisation système.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
