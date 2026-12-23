---
layout: guide
lang: fr
title: "Xbox avec un VPN : point d’accès, câble ou routeur"
description: "La Xbox n’a pas de réglage de proxy. Solutions possibles : un point d’accès Windows, un câble relié à un ordinateur ou un routeur."
entrance: open
order: 18.3
---

# Xbox avec un VPN : point d’accès, câble ou routeur

[English](xbox.md)

Les Xbox Series X|S et Xbox One n’ont pas de réglage de proxy dans leur menu réseau. Dans Paramètres → Général → Paramètres réseau → Paramètres avancés, vous ne trouverez que les paramètres IP, DNS, l’adresse MAC alternative, le port alternatif et les balises QoS. Vous ne pouvez pas saisir une adresse et un port fournis par un téléphone ou un ordinateur. Utilisez un ordinateur Windows avec le VPN activé pour tout l’ordinateur, ou un routeur.

**Ce qu’il vous faut :** une Xbox Series X|S ou Xbox One et, au choix, un ordinateur Windows avec Proxy Workbench ou un routeur avec votre propre serveur.

**Le bouton qu’il vous faut : Tout l’ordinateur**

## Point d’accès mobile sur un ordinateur Windows

1. Ouvrez Proxy Workbench sous Windows et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Ouvrez **Toutes les méthodes et réglages** et activez **Tout l’ordinateur**. Appuyez sur **Oui** quand Windows demande l’autorisation, puis attendez que **Tous les navigateurs et applis** s’affiche. Voir [choisir ce qui passe par le VPN](whole-computer.fr.md).
3. Sous Windows, ouvrez Paramètres → Réseau et Internet → Point d’accès sans fil mobile. Choisissez la connexion Internet à partager, sélectionnez Wi-Fi, notez le nom du réseau et le mot de passe, puis activez le point d’accès mobile.
4. Sur la Xbox, appuyez sur la touche Xbox, ouvrez Profil et système → Paramètres → Général → Paramètres réseau, puis connectez-vous au réseau Wi-Fi de Windows.

Selon la version de Windows, le point d’accès mobile peut partager directement l’adaptateur Wi-Fi ou Ethernet physique, au lieu du tunnel VPN. Vérifiez si la boutique Xbox ou les applications voient le pays du VPN. Si la Xbox affiche encore votre adresse ou région habituelle, utilisez la méthode du câble Ethernet ou un routeur ci-dessous.

## Câble Ethernet entre un ordinateur Windows et la Xbox

1. Reliez la Xbox à l’ordinateur Windows avec un câble Ethernet. Laissez **Tout l’ordinateur** activé dans Proxy Workbench.
2. Sous Windows, appuyez sur Win+R, saisissez `ncpa.cpl`, puis appuyez sur Entrée. Ouvrez les propriétés de l’adaptateur réseau VPN actif, puis l’onglet Partage. Autorisez les autres utilisateurs du réseau à se connecter via la connexion Internet de cet ordinateur et choisissez l’adaptateur Ethernet relié à la Xbox.
3. Sur la Xbox, ouvrez Profil et système → Paramètres → Général → Paramètres réseau → Paramètres avancés. Laissez les paramètres IP et DNS sur Automatique.

## Routeur

C’est la méthode la plus fiable pour la Xbox, et l’ordinateur peut rester éteint. Il vous faut [votre propre serveur](i-have-a-key.fr.md). Dans Proxy Workbench, ouvrez **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur** → **Routeur** et enregistrez un fichier pour WireGuard ou OpenClash. Voir [télé, console ou routeur](tv-console-router.fr.md) et [configurer un routeur](../phone/other-devices.md#router).

## Comment vérifier que cela fonctionne

Lancez Tester la connexion réseau dans les Paramètres réseau de la Xbox, puis ouvrez la boutique ou une application vidéo. Si la boutique ou le service affiche le pays du VPN et non votre adresse habituelle, le trafic passe par le VPN.

## Ce qui passe par le VPN et comment rétablir la connexion

- Quand le tunnel Windows ou le routeur achemine le trafic de la Xbox, la boutique, les applications vidéo et les téléchargements passent par le VPN.
- Les jeux en ligne et les discussions de groupe utilisent UDP. Sur les serveurs gratuits, UDP peut être lent ou entraîner un NAT strict. Pour jouer en ligne via UDP, un routeur avec votre propre serveur est la solution la plus fiable.
- La Xbox n’a pas de réglage de proxy à désactiver. Quand vous avez terminé, désactivez le point d’accès mobile ou le partage de connexion Internet sous Windows, puis reconnectez la Xbox à votre Wi-Fi ou routeur domestique habituel.

## Si ça n’a pas marché

- **La Xbox affiche encore votre adresse habituelle.** Le point d’accès mobile de Windows a peut-être contourné l’adaptateur VPN. Partagez la connexion de l’adaptateur VPN par câble Ethernet ou utilisez un routeur.
- **Les jeux en ligne ou les discussions vocales ne fonctionnent pas.** Le problème vient souvent d’UDP ou du NAT sur un serveur gratuit. Essayez un autre serveur ou votre propre serveur sur un routeur.
- **Il n’y a plus Internet après avoir débranché le câble.** Reconnectez la Xbox au Wi-Fi domestique et vérifiez que les paramètres IP et DNS sont sur Automatique.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
