---
layout: guide
lang: fr
title: "Xbox avec un VPN : point d’accès, câble ou routeur"
description: "La Xbox n’a pas de réglage de proxy. Solutions possibles : un point d’accès Windows, un câble relié à un ordinateur ou un routeur."
entrance: open
order: 19
---

# Xbox avec un VPN : point d’accès, câble ou routeur

[English](xbox.md)

Les Xbox Series X|S et Xbox One n’ont pas de réglage de proxy dans leur menu réseau. Dans Paramètres → Général → Paramètres réseau → Paramètres avancés, vous ne trouverez que les paramètres IP et DNS, l’adresse MAC alternative, le port alternatif et les balises QoS. Vous ne pouvez pas saisir une adresse et un port fournis par un téléphone ou un ordinateur. Utilisez un ordinateur Windows avec le VPN activé pour tout l’ordinateur, ou un routeur.

**Ce qu’il vous faut :** une Xbox Series X|S ou Xbox One et, au choix, un ordinateur Windows avec Proxy Workbench ou un routeur avec votre propre serveur.

**Le bouton qu’il vous faut : Tout l’ordinateur**

## Point d’accès mobile sur un ordinateur Windows

Sur Windows 11 24H2 ou une version ultérieure, Proxy Workbench peut créer un réseau Wi-Fi temporaire avec le VPN en un seul bouton :

1. Fermez Proxy Workbench et relancez-le en tant qu’administrateur.
2. Connectez-vous via un serveur, activez **Tout l’ordinateur** et **Toujours masquer mon adresse**, puis supprimez toutes les exceptions pour les applications.
3. Ouvrez **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → Télé et console** et appuyez sur **Partager le VPN via le Wi-Fi**.
4. Sur la Xbox, connectez-vous au réseau Wi-Fi affiché avec le nouveau mot de passe et configurez manuellement le DNS sur `1.1.1.1` et `1.0.0.1` dans les paramètres réseau de la console.
5. Quand vous avez terminé, appuyez sur **Désactiver le partage Wi-Fi et restaurer les réglages**. Rétablissez vos anciens paramètres DNS sur la Xbox. Tant que le partage est actif, une coupure du VPN interrompt la connexion de la console.

Sur les versions plus anciennes de Windows, vous pouvez essayer manuellement le point d’accès sans fil mobile intégré :

1. Ouvrez Proxy Workbench sous Windows et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Ouvrez **Toutes les méthodes et réglages** et activez **Tout l’ordinateur**. Appuyez sur **Oui** quand Windows demande l’autorisation, puis attendez que **Tous les navigateurs et applis** s’affiche. Voir [choisir ce qui passe par le VPN](whole-computer.fr.md).
3. Sous Windows, ouvrez Paramètres → Réseau et Internet → Point d’accès sans fil mobile. Choisissez la connexion Internet à partager, sélectionnez Wi-Fi, notez le nom du réseau et le mot de passe, puis activez le point d’accès sans fil mobile.
4. Sur la Xbox, appuyez sur la touche Xbox, ouvrez Profil et système → Paramètres → Général → Paramètres réseau, puis connectez-vous à ce réseau Wi-Fi Windows.

Selon la version de Windows, le point d’accès sans fil mobile peut partager directement la carte Wi-Fi ou Ethernet physique au lieu du tunnel VPN. Vérifiez si la boutique Xbox ou les applications voient le pays du VPN ; si la Xbox affiche encore votre adresse ou région habituelle, utilisez le bouton ci-dessus sous Windows 11 24H2+, la méthode du câble Ethernet ou un routeur ci-dessous.

## Câble Ethernet entre un ordinateur Windows et la Xbox

1. Reliez la Xbox à l’ordinateur Windows avec un câble Ethernet. Laissez **Tout l’ordinateur** activé dans Proxy Workbench.
2. Sous Windows, appuyez sur Win+R, saisissez `ncpa.cpl`, puis appuyez sur Entrée. Ouvrez les propriétés de la carte réseau VPN active, puis l’onglet Partage. Autorisez d’autres utilisateurs du réseau à se connecter via la connexion Internet de cet ordinateur et choisissez la carte Ethernet reliée à la Xbox.
3. Sur la Xbox, ouvrez Profil et système → Paramètres → Général → Paramètres réseau → Paramètres avancés. Laissez les paramètres IP et DNS sur Automatique.

## Routeur

C’est la méthode la plus fiable pour la Xbox, et l’ordinateur peut rester éteint. Il vous faut [votre propre serveur](i-have-a-key.fr.md). Dans Proxy Workbench, ouvrez **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur** → **Routeur** et enregistrez un fichier pour WireGuard ou OpenClash. Voir [télé, console ou routeur](tv-console-router.fr.md) et [configurer un routeur](../phone/other-devices.md#router).

Si vous disposez d’un ordinateur Linux allumé en permanence, relié au routeur par câble Ethernet et équipé de Docker, vous pouvez aussi utiliser un [VPN pour toute la maison](home-gateway.fr.md) : configurez l’IP, la passerelle et le DNS de la Xbox pour passer par ce conteneur sans modifier le routeur. Pour les jeux en ligne et les discussions vocales en UDP, votre propre serveur reste préférable à un serveur gratuit.

## Xbox Cloud Gaming

Selon les [exigences de Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), le cloud gaming nécessite une vitesse de téléchargement d’au moins 20 Mbit/s (jusqu’à 18 Mbit/s en 1080p et jusqu’à 30 Mbit/s en 1440p), une faible latence et peu de paquets perdus via Ethernet ou Wi-Fi 5 GHz. Sur un ordinateur, vérifiez [Vitesse et adresse](check-connection.fr.md) ; sur Android, ouvrez **Plus → Jeux et appels** et **Plus → Vitesse et adresse** ([Android](phone-android.fr.md)). Les serveurs gratuits maintiennent rarement un flux stable : utilisez [votre propre serveur](i-have-a-key.fr.md).

## Comment vérifier que cela fonctionne

Lancez Tester la connexion réseau sur la Xbox, puis ouvrez la boutique ou une application vidéo : elle doit afficher le pays du VPN.

## Ce qui passe par le VPN et comment rétablir la connexion

- Avec un tunnel Windows ou un routeur, la boutique, les applications vidéo et les téléchargements passent par le VPN ; les jeux en ligne et les discussions vocales en UDP fonctionnent mieux avec votre propre serveur sur un routeur.
- Quand vous avez terminé, désactivez le point d’accès sans fil mobile ou le partage de connexion Internet sous Windows, puis reconnectez la Xbox à votre Wi-Fi domestique.

## Si ça n’a pas marché

- **La Xbox affiche encore votre adresse habituelle.** Le point d’accès sans fil mobile de Windows a contourné le VPN : utilisez le partage par câble Ethernet ou un routeur.
- **Les jeux en ligne ou les discussions vocales ne fonctionnent pas.** Le problème vient souvent de l’UDP ou du NAT sur un serveur gratuit. Essayez un autre serveur ou votre propre serveur sur un routeur.
- **Il n’y a plus d’Internet après avoir débranché le câble.** Reconnectez la Xbox au Wi-Fi domestique avec les paramètres IP et DNS sur Automatique.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
