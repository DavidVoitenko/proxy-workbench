---
layout: guide
lang: fr
title: "PlayStation : PS5 et PS4 avec un VPN"
description: "Saisissez l’adresse et le port fournis par un téléphone Android ou un ordinateur dans les réglages réseau de la PlayStation."
entrance: open
order: 18.1
---

# PlayStation : PS5 et PS4 avec un VPN

[Русский](playstation.ru.md)

Vous ne pouvez pas installer d’application VPN sur une PlayStation, mais ses réglages réseau acceptent un proxy. Un proxy est une adresse de votre téléphone ou de votre ordinateur qui fait passer le trafic web de la console par le VPN.

**Il vous faut :** une PS5 ou une PS4, ainsi qu’un téléphone Android ou un ordinateur connecté au même Wi-Fi domestique ou au point d’accès du téléphone, ou au même routeur par câble. Un Wi-Fi invité sépare les appareils et ne fonctionnera pas.

**Le bouton qu’il vous faut : Partager le VPN** (Android)

## Depuis un téléphone Android

1. Connectez **Workbench VPN** sur le téléphone via un serveur. Le mode de contournement direct ne permet pas le partage. Pour installer l’application : [Android](phone-android.fr.md).
2. Ouvrez **Plus → Partager le VPN** et appuyez sur **Activer le partage**. Gardez cette page ouverte : l’**Adresse** et le **Port** se trouvent juste sous les étapes (le port est généralement `8899`).
3. Connectez la PlayStation au même Wi-Fi, au point d’accès du téléphone ou au même routeur domestique avec un câble LAN.
4. Ouvrez les réglages du proxy sur la console :
   - Sur PS5, ouvrez **Paramètres → Réseau → Paramètres → Configurer la connexion Internet**. Sélectionnez votre réseau Wi-Fi ou LAN, appuyez sur la touche **Options** de la manette DualSense, choisissez **Paramètres avancés**, puis ouvrez **Serveur proxy**.
   - Sur PS4, ouvrez **Paramètres → Réseau → Configurer la connexion Internet**, choisissez **Utiliser le Wi-Fi** ou **Utiliser un câble LAN**, puis **Personnalisé**. Laissez **Réglage de l’adresse IP** sur **Automatique**, **Nom d’hôte DHCP** sur **Ne pas spécifier**, **Réglages DNS** sur **Automatique** et **Réglages MTU** sur **Automatique**, jusqu’à ce que **Serveur proxy** apparaisse.
   - Si un nom de réglage a changé après une mise à jour du système, ouvrez les réglages du réseau enregistré et cherchez **Serveur proxy**.
5. Choisissez **Utiliser**, puis saisissez l’adresse et le port affichés sur le téléphone. La PlayStation ne propose pas de champs pour le nom d’utilisateur ou le mot de passe du proxy.
6. Lancez **Tester la connexion Internet** sur la console. Le téléphone vous demande si l’appareil est à vous : appuyez sur **Oui**. Relancez **Tester la connexion Internet**.

**Comment vérifier que ça fonctionne :** le test de connexion sur la PlayStation réussit, l’adresse de la console apparaît sous **Appareils autorisés** sur le téléphone, et la boutique ou la vidéo s’ouvre dans le pays du VPN.

## Depuis un ordinateur

1. Ouvrez Proxy Workbench sur l’ordinateur et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur**, puis sur **Télé et console**, **Console ou télé avec réglage de proxy** et **Afficher l’adresse et le port**. L’**Adresse** et le **Port** s’affichent sur cette page (le port est généralement `8888`, `8080` ou `3128`). Sur un Wi-Fi public sans mot de passe, l’application demande d’abord votre accord, car d’autres personnes utilisent ce réseau.
3. Saisissez cette adresse et ce port sur la PS5 ou la PS4, dans le même menu **Serveur proxy**, puis choisissez **Utiliser**.
4. Lancez **Tester la connexion Internet** sur la PlayStation. Appuyez sur **Oui, autoriser** sur l’ordinateur, puis relancez **Tester la connexion Internet** sur la console.

**Comment vérifier que ça fonctionne :** l’ordinateur affiche **La connexion passe par cet ordinateur.** à côté de l’adresse de la console, et le test de la PlayStation réussit.

## Ce qui passe par le VPN et comment rétablir la connexion

- PlayStation Store, les applications vidéo et les téléchargements de jeux passent par le VPN (TCP uniquement).
- Les jeux en ligne utilisent surtout UDP et contournent le proxy. Pour jouer en ligne, il faut un routeur avec [votre propre serveur](i-have-a-key.fr.md). Voir [télé, console ou routeur](tv-console-router.fr.md).
- Sur le téléphone Android, l’autorisation ne dure que le temps de la session. Si le VPN ou le Wi-Fi se coupe, le partage s’arrête automatiquement. Appuyez sur **Déconnecter** à côté de l’appareil ou sur **Arrêter le partage** pour y mettre fin.
- Sur l’ordinateur, l’accès reste enregistré sur le même réseau domestique après un redémarrage (jusqu’à 8 appareils à la fois). Appuyez sur **Retirer** à côté de l’appareil ou sur **Désactiver pour tous** pour y mettre fin.
- Quand le partage s’arrête ou que l’ordinateur est éteint, la PlayStation n’a plus Internet. Ouvrez le même menu **Serveur proxy** et réglez-le sur **Ne pas utiliser**.

## Si ça n’a pas marché

- **Le téléphone ou l’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique, et non sur un Wi-Fi invité. Autorisez les connexions entrantes si le pare-feu de l’ordinateur vous le demande.
- **Ça a fonctionné, puis ça s’est arrêté.** Le routeur a peut-être attribué une nouvelle adresse au téléphone ou à l’ordinateur, ou le partage du téléphone s’est arrêté. Vérifiez l’écran et saisissez l’adresse et le port actuels sur la console.
- **La boutique s’ouvre, mais pas les jeux en ligne.** Le trafic de jeu en UDP contourne le proxy. Pour jouer en ligne, il faut un routeur avec votre propre serveur.
- **Internet ne fonctionne plus après l’arrêt du partage.** Réglez de nouveau **Serveur proxy** sur **Ne pas utiliser** sur la PlayStation.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
