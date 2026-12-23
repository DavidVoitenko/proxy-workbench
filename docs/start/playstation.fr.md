---
layout: guide
lang: fr
title: "PlayStation : PS5 et PS4 avec un VPN"
description: "Saisissez l’adresse et le port fournis par un téléphone Android ou un ordinateur dans les réglages réseau de la PlayStation."
entrance: open
order: 18.1
---

# PlayStation : PS5 et PS4 avec un VPN

[English](playstation.md)

Vous ne pouvez pas installer d’application VPN sur une PlayStation, mais ses réglages réseau acceptent un proxy. Utilisez un téléphone Android ou un ordinateur connecté au même réseau domestique.

**Le bouton qu’il vous faut : Partager le VPN avec un téléviseur** (Android)

## Depuis un téléphone Android

1. Connectez **Workbench VPN** sur le téléphone via un serveur. Le mode direct ne permet pas le partage. [Android](phone-android.fr.md).
2. Ouvrez **Plus → Partager le VPN avec un téléviseur** et appuyez sur **Activer le partage**. L’écran affiche une adresse et un port. Gardez cette page ouverte.
3. Connectez la PlayStation au même Wi-Fi, au point d’accès du téléphone ou au même routeur domestique avec un câble LAN.
4. Ouvrez les réglages du proxy sur la console :
   - Sur PS5, ouvrez Paramètres → Réseau → Paramètres → Configurer la connexion Internet. Choisissez votre réseau, appuyez sur la touche Options de la manette, ouvrez Paramètres avancés, puis Serveur proxy.
   - Sur PS4, ouvrez Paramètres → Réseau → Configurer la connexion Internet. Choisissez Wi-Fi ou Câble LAN, puis Personnalisé. Laissez IP, DHCP, DNS et MTU sur Automatique ou Non spécifié jusqu’à l’écran Serveur proxy.
   - Si le nom d’un réglage a changé après une mise à jour du système, ouvrez les réglages du réseau enregistré et cherchez Serveur proxy.
5. Choisissez Utiliser, puis saisissez l’adresse et le port du téléphone. La PlayStation ne propose pas de champs pour le nom d’utilisateur ou le mot de passe du proxy.
6. Lancez Tester la connexion Internet. Le téléphone vous demande si l’appareil est à vous : appuyez sur **Oui**. Relancez le test sur la PlayStation.

## Depuis un ordinateur

1. Ouvrez Proxy Workbench sur l’ordinateur et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Téléphone et autres appareils**, puis sur **Télé et console**, **Console ou télé avec réglage de proxy** et **Afficher l’adresse et le port**.
3. Saisissez cette adresse et ce port sur la PS5 ou la PS4, dans le même menu Serveur proxy.
4. Lancez le test de connexion Internet sur la PlayStation. Appuyez sur **Oui, autoriser** sur l’ordinateur, puis relancez le test sur la console.

## Ce qui passe par le VPN et comment rétablir la connexion

- PlayStation Store, les applications vidéo et les téléchargements de jeux passent par le VPN.
- Les jeux en ligne utilisent surtout UDP et contournent le proxy. Pour les faire passer par le VPN, il faut un routeur avec [votre propre serveur](i-have-a-key.fr.md). Voir [télé, console ou routeur](tv-console-router.fr.md).
- L’autorisation sur le téléphone ne dure que le temps de la session. Si le VPN ou le Wi-Fi se coupe, le partage s’arrête automatiquement.
- Quand le partage s’arrête ou que l’ordinateur est éteint, la PlayStation n’a plus Internet. Dans le même menu réseau, réglez Serveur proxy sur Ne pas utiliser.

## Si ça n’a pas marché

- **Le téléphone ou l’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique. Un réseau invité sépare les appareils. Autorisez les connexions entrantes si l’ordinateur vous le demande.
- **Ça a fonctionné, puis ça s’est arrêté.** Le routeur a peut-être attribué une nouvelle adresse au téléphone ou à l’ordinateur, ou le partage du téléphone s’est arrêté. Vérifiez l’adresse et saisissez-la de nouveau.
- **La boutique s’ouvre, mais pas les jeux en ligne.** Le trafic de jeu en UDP contourne le proxy. Il faut un routeur pour jouer en ligne via le VPN.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
