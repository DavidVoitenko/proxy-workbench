---
layout: guide
lang: fr
title: "Nintendo Switch et Switch 2 avec un VPN"
description: "Saisissez l’adresse et le port fournis par un téléphone Android ou un ordinateur dans les paramètres réseau de la Switch."
entrance: open
order: 18
---

# Nintendo Switch et Switch 2 avec un VPN

[English](nintendo-switch.md)

Vous ne pouvez pas installer d’application VPN sur une Nintendo Switch ou une Switch 2, mais leurs paramètres réseau permettent de configurer un proxy manuellement. Le proxy est une adresse de votre téléphone ou de votre ordinateur qui fait passer le trafic web de la console par le VPN.

**Ce qu’il vous faut :** une Nintendo Switch ou une Switch 2, et un téléphone Android ou un ordinateur connecté au même Wi-Fi domestique ou au point d’accès du téléphone, ou relié au même routeur par câble. Un Wi-Fi invité sépare les appareils et ne fonctionnera pas.

**Le bouton qu’il vous faut : Partager le VPN** (Android)

## Depuis un téléphone Android

1. Connectez **Workbench VPN** sur le téléphone via un serveur. Le mode de contournement direct ne permet pas le partage. Pour installer l’application : [Android](phone-android.fr.md).
2. Sur la page principale, appuyez sur **Partager le VPN avec un téléviseur** (ou ouvrez **Plus → Partager le VPN**) et appuyez sur **Activer le partage**. Gardez cette page ouverte : l’**Adresse** et le **Port** se trouvent juste sous les étapes (le port est généralement `8899`).
3. Connectez la Switch ou la Switch 2 au même Wi-Fi, au point d’accès du téléphone ou au même routeur avec un câble LAN.
4. Ouvrez les paramètres du proxy ([guide Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)) : Menu HOME → Paramètres de la console → Internet → Paramètres Internet. Pour le Wi-Fi, choisissez votre réseau sous Réseaux enregistrés ; sur Switch 2 en LAN via la station d’accueil, choisissez Connexion par câble sous Réseaux enregistrés. Sélectionnez Modifier les paramètres → Paramètres proxy → Oui.
5. Saisissez l’adresse du téléphone dans Serveur et le port dans Port. Laissez Authentification automatique désactivée (laissez vides les champs du nom d’utilisateur et du mot de passe). Sélectionnez Enregistrer, puis **OK**.
6. Connectez-vous au réseau ou lancez Tester la connexion. Le téléphone vous demande si l’appareil est à vous : appuyez sur **Oui**. Relancez Tester la connexion sur la console.

**Comment vérifier que cela fonctionne :** Tester la connexion réussit, l’adresse de la console apparaît sous **Appareils autorisés** sur le téléphone, et Nintendo eShop ou une vidéo s’ouvre dans le pays du VPN.

## Depuis un ordinateur

1. Ouvrez Proxy Workbench sur l’ordinateur et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur**, puis sur **Télé et console**, **Console ou télé avec réglage de proxy** et **Afficher l’adresse et le port**. L’**Adresse** et le **Port** apparaissent sur cette page (le port est généralement `8888`, `8080` ou `3128`). Sur un Wi-Fi public sans mot de passe, l’application vous demande d’abord votre accord, car d’autres personnes utilisent ce réseau.
3. Saisissez cette adresse et ce port sur la Switch ou la Switch 2, dans Paramètres proxy. Laissez Authentification automatique désactivée, puis sélectionnez Enregistrer et **OK**.
4. Lancez Tester la connexion sur la console. Appuyez sur **Oui, autoriser** sur l’ordinateur, puis relancez Tester la connexion.

**Comment vérifier que cela fonctionne :** l’ordinateur affiche **La connexion passe par cet ordinateur.** à côté de l’adresse de la console, et le test de connexion réussit.

Sur Windows 11 24H2 ou une version ultérieure, vous pouvez aussi partager le VPN lui-même via un réseau Wi-Fi temporaire, sans régler de proxy : lancez Proxy Workbench en tant qu’administrateur, connectez-vous via un serveur avec **Tout l’ordinateur** et **Toujours masquer mon adresse**, appuyez sur **Partager le VPN via le Wi-Fi** sous **Télé et console**, connectez la Switch ou la Switch 2 à ce réseau, puis réglez le DNS manuellement sur `1.1.1.1` et `1.0.0.1`. Ce mode fait aussi passer l’UDP (jeux en ligne et chat vocal) et bloque Internet en direct si le VPN se coupe. Pour arrêter, appuyez sur **Désactiver le partage Wi-Fi et restaurer les réglages**.

## Ce qui passe par le VPN et comment rétablir la connexion

- Nintendo eShop, les mises à jour, les téléchargements et les vidéos passent par le VPN (TCP uniquement).
- Les jeux en ligne utilisent surtout UDP et contournent le proxy. Pour jouer en ligne, il faut un routeur avec [votre propre serveur](i-have-a-key.fr.md), ou le réseau Wi-Fi temporaire sur Windows 11 24H2+ (décrit ci-dessus). Voir [une télé, une console ou un routeur](tv-console-router.fr.md).
- Sur le téléphone Android, l’autorisation ne dure que le temps de la session. Si le VPN ou le Wi-Fi se coupe, le partage s’arrête automatiquement. Appuyez sur **Déconnecter** à côté de l’appareil ou sur **Arrêter le partage** pour y mettre fin.
- Sur l’ordinateur, l’accès reste enregistré sur le même réseau domestique après un redémarrage (jusqu’à 8 appareils à la fois). Appuyez sur **Retirer** à côté de l’appareil ou sur **Désactiver pour tous** pour y mettre fin.
- Quand le partage s’arrête ou que l’ordinateur est éteint, la console n’a plus Internet. Désactivez Paramètres proxy et sélectionnez Enregistrer.

## Si cela ne fonctionne pas

- **Le téléphone ou l’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique, pas sur un Wi-Fi invité. Autorisez les connexions entrantes si le pare-feu de l’ordinateur vous le demande.
- **Cela a fonctionné, puis s’est arrêté.** Le routeur a peut-être attribué une nouvelle adresse au téléphone ou à l’ordinateur, ou le partage du téléphone s’est arrêté. Vérifiez l’écran et saisissez l’adresse et le port actuels.
- **eShop s’ouvre, mais pas les jeux en ligne.** Le trafic de jeu en UDP contourne le proxy. Pour jouer en ligne, il faut un routeur avec votre propre serveur.
- **La console n’a plus Internet après l’arrêt du partage.** Désactivez Paramètres proxy sur la Switch ou la Switch 2 et enregistrez.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
