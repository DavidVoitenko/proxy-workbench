---
layout: guide
lang: fr
title: "Télé, console ou routeur"
description: "Utilisez le VPN sur un téléviseur, une PlayStation, une Switch, une Xbox, une Apple TV ou dans toute la maison."
entrance: open
order: 16
---

# Télé, console ou routeur

[English](tv-console-router.md)

On ne peut pas toujours installer un VPN sur une console ou un téléviseur. Un proxy est une adresse de votre téléphone ou de votre ordinateur qui fait passer le trafic web par le VPN. Votre ordinateur, votre téléphone Android ou votre routeur peuvent vous aider. Repérez votre appareil.

| Appareil | Solution | L’ordinateur doit-il rester allumé ? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.fr.md), [Nintendo Switch et Switch 2](nintendo-switch.fr.md), téléviseur avec réglage de proxy | Une adresse et un port fournis par un téléphone Android ou un ordinateur | Oui (ou un téléphone) |
| [Un téléphone Android antérieur à la version 8](#old-phone) | Une adresse et un port fournis par un ordinateur | Oui |
| [Android TV, Google TV, boîtiers et Fire TV](android-tv.fr.md) | Notre application directement sur le téléviseur | Non |
| [Xbox (Series X, Series S, One)](xbox.fr.md) | Un Wi-Fi temporaire en un clic sous Windows 11 24H2+, un point d’accès Windows ou un câble Ethernet, un routeur ou une [passerelle Linux filaire](home-gateway.fr.md) | Oui, ou un routeur / Linux |
| [Apple TV (tvOS)](apple-tv.fr.md) | Une application gratuite de l’App Store (tvOS 17+), une [passerelle Linux filaire](home-gateway.fr.md), un routeur, la recopie AirPlay ou un câble HDMI | Non (appli/routeur) / Linux |
| [Téléviseurs sans Android (Samsung, LG)](tv-samsung-lg.fr.md) | Un câble HDMI, la recopie de l’écran entier, un routeur ou une [passerelle Linux filaire](home-gateway.fr.md) (proxy sur de rares modèles seulement) | Oui, ou un routeur / Linux |
| Toute la maison | Un routeur et votre propre serveur, ou une [passerelle Linux filaire](home-gateway.fr.md) | Non (routeur) / Linux |

Guides par appareil : [PlayStation](playstation.fr.md) · [Nintendo Switch](nintendo-switch.fr.md) · [Xbox](xbox.fr.md) · [Apple TV](apple-tv.fr.md) · [Android TV, Fire TV, Apple TV, Samsung et LG](android-tv.fr.md) · [VPN pour toute la maison](home-gateway.fr.md) · [Quelle méthode convient à ma télé](tv-brands.fr.md) · [Fire TV Stick](fire-tv.fr.md) · [Samsung et LG](tv-samsung-lg.fr.md).

## PlayStation, Nintendo Switch ou téléviseur avec réglage de proxy (depuis un ordinateur)

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur**, puis sur **Télé et console** et **Console ou télé avec réglage de proxy**.
3. Appuyez sur **Afficher l’adresse et le port**. L’**Adresse** et le **Port** s’affichent sur cette page (généralement le port `8888`, `8080` ou `3128`). Sur un Wi-Fi public sans mot de passe, l’application vous demande d’abord votre accord, car d’autres personnes partagent ce réseau.
4. Sur la console ou le téléviseur, ouvrez les réglages réseau, choisissez votre réseau domestique, activez le serveur proxy et saisissez cette adresse et ce port. Laissez le nom et le mot de passe vides.
5. Lancez le test de connexion Internet sur la console. Il peut échouer la première fois. L’ordinateur vous demande si l’appareil est à vous : appuyez sur **Oui, autoriser**.
6. Relancez le test sur la console.

L’ordinateur affiche **La connexion passe par cet ordinateur.** à côté de l’appareil. Jusqu’à 8 appareils peuvent l’utiliser en même temps, et l’accès reste enregistré sur le même réseau domestique après un redémarrage. Utilisez **Retirer** à côté d’un appareil ou **Désactiver pour tous** pour arrêter le partage. Les appareils accèdent uniquement à Internet, jamais à l’ordinateur lui-même ni au reste de votre réseau domestique.

La boutique, les vidéos et les téléchargements passent alors par l’ordinateur. Les jeux en ligne contournent généralement un proxy : pour les faire passer par le VPN, il faut un routeur. Quand l’ordinateur est éteint, désactivez aussi le proxy sur la console, sinon elle n’a plus Internet.

<a id="old-phone"></a>

## Un téléphone Android antérieur à la version 8

1. Suivez les étapes 1 à 3 ci-dessus sur l’ordinateur pour obtenir l’**Adresse** et le **Port**.
2. Sur le téléphone, ouvrez **Paramètres → Wi-Fi** (ou **Réseau et Internet → Wi-Fi**). Maintenez le doigt sur votre réseau Wi-Fi domestique ou appuyez sur son icône de paramètres, puis choisissez **Modifier le réseau**.
3. Ouvrez **Options avancées**, réglez **Proxy** sur **Manuel**, saisissez l’**Adresse** et le **Port** de l’ordinateur, puis appuyez sur **Enregistrer**.
4. Ouvrez une page dans le navigateur du téléphone. Cela peut échouer la première fois. Sur l’ordinateur, appuyez sur **Oui, autoriser**, puis rechargez la page sur le téléphone.

Certaines applications ignorent le proxy Wi-Fi et contournent l’ordinateur. Lorsque l’ordinateur est éteint ou que vous quittez votre domicile, réglez de nouveau **Proxy** sur **Aucun** dans les mêmes paramètres Wi-Fi, sinon le téléphone n’aura plus Internet sur ce réseau.

## Depuis un téléphone Android

Sur un téléviseur Android TV, Google TV ou un boîtier TV, installez Workbench VPN directement sur le téléviseur. Pour une PlayStation, une Switch, un autre téléviseur avec un menu de proxy ou une tablette connectés au même Wi-Fi ou au point d’accès du téléphone, celui-ci peut partager son VPN ([pourquoi un point d’accès classique contourne le VPN](android-hotspot-vpn.fr.md)) :

1. Connectez Workbench VPN sur le téléphone à un serveur. Le mode de contournement direct ne permet pas le partage.
2. Sur la page principale, touchez **Partager le VPN avec un téléviseur** (ou ouvrez **Plus → Partager le VPN**) et touchez **Activer le partage**. L’**Adresse** et le **Port** s’affichent sur la page (généralement le port `8899`).
3. Sur le téléviseur, la console ou la tablette, ouvrez les réglages réseau, connectez-vous au même Wi-Fi ou point d’accès, choisissez un proxy manuel et saisissez cette adresse et ce port. Laissez le nom d’utilisateur et le mot de passe vides.
4. Quand l’appareil se connecte, le téléphone vous demande si c’est le vôtre. Touchez **Oui**. L’appareil apparaît sous **Appareils autorisés** et reste autorisé pour cette session seulement.

Avec un réglage de proxy sur un téléviseur ou une console, la boutique, les vidéos et les téléchargements passent par le téléphone (TCP uniquement). Les jeux en ligne et les applications qui ignorent le proxy de l’appareil le contournent. Le partage s’arrête automatiquement si le VPN ou le Wi-Fi se coupe. Vous pouvez toucher **Déconnecter** à côté de n’importe quel appareil autorisé ou **Arrêter le partage** à tout moment. Ensuite, désactivez le proxy sur le téléviseur ou la console pour qu’il retrouve Internet.

## Partager le VPN avec n’importe quel appareil par code QR

1. Sur le téléphone Android où le VPN est connecté à un serveur, ouvrez **Partager le VPN** et activez le partage. Le téléphone affiche un code QR ainsi que l’adresse et le port locaux.
2. Sur l’autre appareil, connectez-vous au même Wi-Fi ou au point d’accès du téléphone.
3. Sur un téléphone ou une tablette, pointez l’appareil photo vers le code QR. Une page s’ouvre avec les étapes pour cet appareil et des boutons pour copier l’adresse et le port. Un ordinateur, un téléviseur ou une console n’a pas d’appareil photo : saisissez l’adresse et le port affichés sur l’écran du téléphone.
   - **iPhone et iPad :** suivez les étapes **Réglages → Wi-Fi → i → Configurer le proxy → Automatique** avec l’adresse `/proxy.pac` affichée sur la page, ou configurez un proxy manuel.
   - **Autre téléphone Android :** téléchargez Workbench VPN directement depuis le premier téléphone si nécessaire, puis touchez **Se connecter via ce téléphone** pour ajouter ce téléphone comme serveur et vous connecter. Les appels et les jeux en ligne fonctionnent aussi via le premier téléphone lorsque son serveur actuel prend en charge UDP. Les étapes pour configurer manuellement le proxy Wi-Fi sont également affichées.
   - **Windows, macOS et Linux :** utilisez l’adresse du script de configuration automatique (`/proxy.pac`) dans les réglages proxy du système, ou configurez un proxy manuel.
   - **ChromeOS, navigateurs de téléviseur et de console :** saisissez manuellement l’adresse et le port, et laissez le nom d’utilisateur et le mot de passe vides.
4. Quand l’autre appareil utilise réellement le proxy, le premier téléphone vous demande si cet appareil est à vous. L’ouverture de la page de configuration ou de `/proxy.pac` ne déclenche pas cette question. Touchez **Oui** une fois pour cette session.

Le fichier `/proxy.pac` fait passer les sites publics par le téléphone sans basculer sur une connexion directe, et laisse uniquement les adresses du réseau domestique en accès direct. Par un proxy, les navigateurs, les vidéos et les téléchargements passent par le téléphone, tandis que la plupart des jeux en ligne et certaines applications ignorent le proxy et le contournent. Un autre téléphone Android équipé de Workbench VPN fait passer toutes les applications par le premier téléphone, y compris les appels et les jeux UDP lorsque le serveur prend en charge UDP. À la fin du partage, désactivez le proxy sur l’autre appareil pour qu’il retrouve Internet.

## Apple TV, Samsung, LG ou Xbox

- **Xbox (Series X|S, One) :** il n’y a pas de réglage de proxy. Utilisez le bouton **Partager le VPN via le Wi-Fi** dans Proxy Workbench sous Windows 11 24H2+ (dans **Télé et console**, lancé en tant qu’administrateur, avec DNS manuel `1.1.1.1` / `1.0.0.1` sur la console), un point d’accès mobile Windows avec **Tout l’ordinateur**, un câble Ethernet avec le partage de connexion Internet de Windows ou un routeur. Consultez le guide [Xbox](xbox.fr.md).
- **Apple TV (tvOS) :** les modèles grand public n’ont pas de menu de proxy manuel dans les réglages Wi-Fi (seuls les profils de configuration via MDM le permettent). Consultez [Apple TV avec un VPN](apple-tv.fr.md) pour les applications gratuites de l’App Store (tvOS 17+), la passerelle Linux domestique, la recopie AirPlay, le câble HDMI ou un routeur.
- **Samsung (Tizen) et LG (webOS) :** les modèles grand public n’ont généralement pas de menu de proxy (seulement les réglages IP et DNS). Reliez un ordinateur avec un câble HDMI et recopiez tout l’écran.
- Le bouton de diffusion ou AirPlay dans un lecteur vidéo ne convient pas : le téléviseur charge alors la vidéo lui-même, en contournant le VPN. Recopiez plutôt tout l’écran (certains services payants interdisent la recopie).

## Pour les utilisateurs avertis : un routeur

Le routeur a besoin de [votre propre serveur](i-have-a-key.fr.md). Les serveurs gratuits s’arrêtent souvent, et toute la maison serait alors privée d’Internet. Sous **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → Routeur**, l’application crée un fichier pour un routeur compatible avec WireGuard ou OpenClash et indique quoi en faire.

## Si ça n’a pas marché

- **Le téléphone ou l’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique. Un réseau invité sépare les appareils. Si le pare-feu de l’ordinateur demande l’autorisation des connexions entrantes, acceptez.
- **Ça a fonctionné, puis ça s’est arrêté.** Le routeur a peut-être attribué une autre adresse à l’ordinateur ou au téléphone, ou le partage du téléphone s’est arrêté. La page affiche l’adresse actuelle : saisissez-la de nouveau sur la console.
- **Pas d’Internet après l’arrêt.** Désactivez le proxy dans les réglages réseau de la console ou du téléviseur.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
