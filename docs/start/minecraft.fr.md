---
layout: guide
lang: fr
title: "Un serveur Minecraft refuse un VPN ou un proxy"
description: "Laissez Minecraft passer en direct pendant que les autres applications restent sur le VPN, sur ordinateur ou Android."
entrance: open
order: 23
---

# Un serveur Minecraft refuse un VPN ou un proxy

[English](minecraft.md)

Un serveur multijoueur Minecraft refuse votre connexion lorsqu’un VPN ou un proxy est activé.

Beaucoup de serveurs multijoueurs bloquent les adresses VPN et proxy connues pour limiter les bots et le contournement de bannissements. L’[aide Minecraft](https://help.minecraft.net/hc/en-us) recommande aussi de vérifier les VPN, proxys, pare-feu, NAT et ports quand le multijoueur échoue. Ne créez une exception que si vous acceptez de montrer votre adresse IP au serveur de jeu. D’autres programmes utilisant le même exécutable Java peuvent aussi passer hors du VPN.

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**.
3. Sur Windows ou Linux, sous **Programmes sans VPN**, cliquez sur **Choisir un programme** et ajoutez le Minecraft Launcher ainsi que le jeu ou le fichier Java qu’il lance (voir [Un programme via le VPN](one-program.fr.md)).
4. Si votre Mac ne propose pas de choix de programme, choisissez **Tous sauf** et saisissez le nom de domaine du serveur. Cela couvre aussi ses sous-domaines.
5. Cliquez sur **Enregistrer**, redémarrez Minecraft et rejoignez le serveur de nouveau.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md) et touchez **Plus**, puis **Applications utilisant le VPN**.
2. Choisissez **Toutes sauf celles choisies** et désactivez Minecraft. Le serveur de jeu verra votre adresse. Si Android bloque les connexions sans VPN, le jeu n’aura plus d’accès à Internet.
3. Revenez en arrière, touchez **Reconnecter** si cela vous est demandé, puis redémarrez Minecraft.

Sur ordinateur, la liste d’exceptions se met en pause tant que **Toujours masquer mon adresse** est activé. Respectez toujours les règles propres à chaque serveur concernant les VPN et les proxys.

## Si ça n’a pas marché

- Le serveur vous refuse toujours. Vérifiez que vous avez bien ajouté l’exécutable Java utilisé par le lanceur.
- Minecraft lui-même est bloqué sur votre réseau. Gardez le VPN activé, activez **Tout l’ordinateur**, puis essayez **Autre serveur** ou [votre propre proxy](own-proxy.fr.md) au lieu d’exclure le jeu.
- Autres erreurs multijoueur. Vérifiez que votre version du jeu correspond à celle du serveur et consultez les conseils relatifs au compte ou au pare-feu dans l’[aide Minecraft](https://help.minecraft.net/hc/en-us).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
