---
layout: guide
lang: fr
title: "PlayStation : PS5 et PS4 avec un VPN"
description: "Saisissez l’adresse et le port fournis par un téléphone Android ou un ordinateur dans les réglages réseau de la PlayStation."
entrance: open
order: 17
---

# PlayStation : PS5 et PS4 avec un VPN

[English](playstation.md)

Vous ne pouvez pas installer d’application VPN sur une PlayStation, mais vous pouvez configurer un proxy ([guide Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). La PlayStation ne prend pas en charge les réseaux IPv6 uniquement.

**Il vous faut :** une PS5 ou une PS4, ainsi qu’un téléphone Android ou un ordinateur sur le même réseau domestique (pas sur un Wi-Fi invité).

**Le bouton qu’il vous faut : Partager le VPN** (Android)

## Depuis un téléphone Android

1. Connectez **Workbench VPN** sur le téléphone via un serveur (le mode de contournement direct ne permet pas le partage ; [guide d’installation](phone-android.fr.md)).
2. Ouvrez **Plus → Partager le VPN** et appuyez sur **Activer le partage**. Votre **Adresse** et votre **Port** s’affichent (généralement `8899`).
3. Connectez la PlayStation au même Wi-Fi, au point d’accès du téléphone ou au routeur domestique par câble LAN.
4. Ouvrez les champs du proxy :
   - PS5 : **Paramètres → Réseau → Paramètres → Configurer la connexion Internet**. Sélectionnez votre réseau, appuyez sur **Options** sur la manette, choisissez **Paramètres avancés**, puis **Serveur proxy**.
   - PS4 : **Paramètres → Réseau → Configurer la connexion Internet → Personnalisé** (laissez IP, DHCP, DNS et MTU sur Automatique jusqu’à ce que **Serveur proxy** apparaisse).
5. Réglez **Serveur proxy** sur **Utiliser** et remplissez les champs exacts : **Adresse** (depuis **Adresse** sur le téléphone ou l’ordinateur) et **Numéro de port** (depuis **Port**). Il n’y a pas de champs d’identifiant. Sélectionnez **Terminé**.
6. Lancez **Tester la connexion Internet**. Appuyez sur **Oui** sur le téléphone, puis relancez le test sur la PlayStation.

**Comment vérifier que ça fonctionne :** le test de connexion sur la PlayStation réussit, l’adresse de la console apparaît sous **Appareils autorisés** sur le téléphone, et la boutique ou la vidéo s’ouvre dans le pays du VPN.

## Depuis un ordinateur

1. Ouvrez Proxy Workbench sur l’ordinateur et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur**, puis sur **Télé et console**, **Console ou télé avec réglage de proxy** et **Afficher l’adresse et le port**. L’**Adresse** et le **Port** s’affichent sur cette page (le port est généralement `8888`, `8080` ou `3128`). Sur un Wi-Fi public sans mot de passe, l’application demande d’abord votre accord, car d’autres personnes utilisent ce réseau.
3. Saisissez cette adresse et ce port sur la PS5 ou la PS4, dans le même menu **Serveur proxy**, puis choisissez **Utiliser**.
4. Lancez **Tester la connexion Internet** sur la PlayStation. Appuyez sur **Oui, autoriser** sur l’ordinateur, puis relancez **Tester la connexion Internet** sur la console.

**Comment vérifier que ça fonctionne :** l’ordinateur affiche **La connexion passe par cet ordinateur.** à côté de l’adresse de la console, et le test de la PlayStation réussit.

Sous Windows 11 24H2 ou une version ultérieure, vous pouvez aussi partager le VPN lui-même via un réseau Wi-Fi temporaire sans réglage de proxy : lancez Proxy Workbench en tant qu’administrateur, connectez-vous via un serveur avec **Tout l’ordinateur** et **Toujours masquer mon adresse**, cliquez sur **Partager le VPN via le Wi-Fi** sous **Télé et console**, connectez la PlayStation à ce réseau et réglez le DNS manuellement sur `1.1.1.1` et `1.0.0.1`. Cette méthode transporte aussi le trafic UDP (jeux en ligne et chat vocal) et bloque l’accès direct à Internet si le VPN se coupe. Pour arrêter, cliquez sur **Désactiver le partage Wi-Fi et restaurer les réglages**.

## Ce qui passe par le VPN et comment rétablir la connexion

- PlayStation Store, les applications vidéo et les téléchargements de jeux passent par le VPN (TCP uniquement).
- Les jeux en ligne utilisent surtout UDP et contournent le proxy. Pour jouer en ligne, il vous faut [votre propre serveur](i-have-a-key.fr.md) sur un routeur, le réseau Wi-Fi temporaire sous Windows 11 24H2+ (décrit ci-dessus), ou un [VPN pour toute la maison](home-gateway.fr.md) sur un ordinateur Linux relié par câble avec votre propre serveur (les serveurs gratuits conviennent pour la boutique, les vidéos et les téléchargements, pas pour jouer en ligne avec des amis). Voir [télé, console ou routeur](tv-console-router.fr.md).
- Sur le téléphone Android, l’autorisation ne dure que le temps de la session. Si le VPN ou le Wi-Fi se coupe, le partage s’arrête automatiquement. Appuyez sur **Déconnecter** à côté de l’appareil ou sur **Arrêter le partage** pour y mettre fin.
- Sur l’ordinateur, l’accès reste enregistré sur le même réseau domestique après un redémarrage (jusqu’à 8 appareils à la fois). Appuyez sur **Retirer** à côté de l’appareil ou sur **Désactiver pour tous** pour y mettre fin.
- Quand le partage s’arrête ou que l’ordinateur est éteint, la PlayStation n’a plus Internet. Ouvrez le même menu **Serveur proxy** et réglez-le sur **Ne pas utiliser**.

## Si ça n’a pas marché

- **Le téléphone ou l’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique, et non sur un Wi-Fi invité. Autorisez les connexions entrantes si le pare-feu de l’ordinateur vous le demande.
- **Ça a fonctionné, puis ça s’est arrêté.** Le routeur a peut-être attribué une nouvelle adresse au téléphone ou à l’ordinateur, ou le partage du téléphone s’est arrêté. Vérifiez l’écran et saisissez l’adresse et le port actuels sur la console.
- **La boutique s’ouvre, mais pas les jeux en ligne.** Le trafic de jeu en UDP contourne le proxy. Pour jouer en ligne, il faut un routeur avec votre propre serveur.
- **Internet ne fonctionne plus après l’arrêt du partage.** Réglez de nouveau **Serveur proxy** sur **Ne pas utiliser** sur la PlayStation.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
