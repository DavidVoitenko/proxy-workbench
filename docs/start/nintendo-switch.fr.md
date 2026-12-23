---
layout: guide
lang: fr
title: "Nintendo Switch et Switch 2 avec un VPN"
description: "Saisissez l’adresse et le port fournis par un téléphone Android ou un ordinateur dans les réglages réseau de la Switch."
entrance: open
order: 18.2
---

# Nintendo Switch et Switch 2 avec un VPN

[English](nintendo-switch.md)

Vous ne pouvez pas installer d’application VPN sur une Nintendo Switch ou une Switch 2, mais leurs réglages réseau permettent de configurer un proxy manuellement. Utilisez un téléphone Android ou un ordinateur connecté au même réseau.

**Le bouton qu’il vous faut : Partager le VPN avec un téléviseur** (Android)

## Depuis un téléphone Android

1. Connectez **Workbench VPN** sur le téléphone via un serveur. Le mode direct ne permet pas le partage. [Android](phone-android.fr.md).
2. Ouvrez **Plus → Partager le VPN avec un téléviseur** et appuyez sur **Activer le partage**. L’écran affiche une adresse et un port.
3. Connectez la Switch ou la Switch 2 au même Wi-Fi, au point d’accès du téléphone ou au même routeur avec un câble LAN.
4. Ouvrez les réglages du proxy : Menu HOME → Paramètres de la console → Internet → Paramètres Internet. Sélectionnez votre réseau enregistré, choisissez Modifier les paramètres, puis activez Paramètres proxy. Si le nom d’un réglage diffère légèrement après une mise à jour de la Switch ou de la Switch 2, ouvrez les réglages du réseau enregistré et cherchez Proxy.
5. Saisissez l’adresse du téléphone dans Serveur et le port dans Port. Laissez Authentification automatique sur Désactivée. Choisissez Enregistrer, puis **OK**.
6. Connectez-vous au réseau ou lancez le test de connexion. Le téléphone vous demande si l’appareil est à vous : appuyez sur **Oui**. Relancez le test sur la console.

## Depuis un ordinateur

1. Ouvrez Proxy Workbench sur l’ordinateur et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Téléphone et autres appareils**, puis sur **Télé et console**, **Console ou télé avec réglage de proxy** et **Afficher l’adresse et le port**.
3. Saisissez cette adresse et ce port sur la Switch ou la Switch 2, dans Paramètres proxy, puis enregistrez.
4. Lancez le test de connexion sur la console. Appuyez sur **Oui, autoriser** sur l’ordinateur, puis relancez le test.

## Ce qui passe par le VPN et comment rétablir la connexion

- Nintendo eShop, les mises à jour, les téléchargements et les vidéos passent par le VPN.
- Les jeux en ligne utilisent surtout UDP et contournent le proxy. Pour les faire passer par le VPN, il faut un routeur avec [votre propre serveur](i-have-a-key.fr.md). Voir [télé, console ou routeur](tv-console-router.fr.md).
- L’autorisation sur le téléphone ne dure que le temps de la session. Si le VPN ou le Wi-Fi se coupe, le partage s’arrête automatiquement.
- Quand le partage s’arrête ou que l’ordinateur est éteint, la console n’a plus Internet. Réglez Paramètres proxy sur Désactivé et enregistrez.

## Si ça n’a pas marché

- **Le téléphone ou l’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique. Un réseau invité sépare les appareils. Autorisez les connexions entrantes si l’ordinateur vous le demande.
- **Ça a fonctionné, puis ça s’est arrêté.** Le routeur a peut-être attribué une nouvelle adresse au téléphone ou à l’ordinateur, ou le partage du téléphone s’est arrêté. Vérifiez l’adresse et saisissez-la de nouveau.
- **eShop s’ouvre, mais pas les jeux en ligne.** Le trafic de jeu en UDP contourne le proxy. Il faut un routeur pour jouer en ligne via le VPN.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
