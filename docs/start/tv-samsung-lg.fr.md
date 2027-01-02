---
layout: guide
lang: fr
title: "Téléviseurs Samsung et LG avec un VPN"
description: "Aucune de nos applications VPN ne s’installe sur Tizen ou webOS. Utilisez la passerelle domestique, ou un ordinateur ou téléphone à côté de la télé."
entrance: open
order: 20.3
---

# Téléviseurs Samsung et LG avec un VPN

[English](tv-samsung-lg.md)

Les téléviseurs Samsung utilisent Tizen et ceux de LG utilisent webOS. Notre application ne peut pas y être installée. Leurs réglages réseau permettent de saisir l’adresse, le masque, la passerelle et le DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), mais ils n’ont aucun menu pour un proxy HTTP, il est donc impossible d’y saisir l’adresse et le port de notre programme.

## Par la passerelle domestique

**Ce qu’il vous faut :** un ordinateur Linux toujours allumé et relié au routeur par câble. [Configurez d’abord la passerelle](home-gateway.fr.md) ; elle affiche les quatre valeurs à saisir sur la télé.

1. Samsung : ouvrez Paramètres → Général (ou Connexion) → Réseau → État du réseau → Paramètres IP. Réglez Paramètre IP et Paramètre DNS sur Saisir manuellement.
2. LG avec webOS 6 ou plus récent : ouvrez Tous les paramètres → Général → Réseau, choisissez la connexion filaire ou Wi-Fi, puis Modifier (en Wi-Fi : Paramètres Wi-Fi avancés). Désactivez Définir automatiquement. Sur les anciens modèles, partez de Tous les paramètres → Réseau ou Connexion.
3. Saisissez l’adresse IP, le masque de sous-réseau, la passerelle et le DNS indiqués par la passerelle, puis connectez-vous.
4. Pour revenir en arrière, remettez tout sur automatique.

[Vérifiez aussi IPv6](home-gateway.fr.md#vérifier-lipv6) dans le routeur, sinon une partie du trafic passe hors du VPN.

<a id="through-a-windows-computer"></a>

## Par un ordinateur Windows

La télé se connecte au réseau Wi-Fi créé par l’ordinateur.

1. Dans Proxy Workbench, choisissez **Internet**, cliquez sur **Se connecter**, ouvrez **Toutes les méthodes et réglages** et activez **Tout l’ordinateur**. Cliquez sur **Oui** quand Windows le demande.
2. Dans Windows, ouvrez Paramètres → Réseau et Internet → Point d’accès sans fil mobile et activez-le.
3. Sur la télé, connectez-vous à ce réseau Wi-Fi.

Certaines versions de Windows partagent la connexion habituelle hors du VPN. Si la télé affiche encore votre pays habituel, utilisez la passerelle ou un [câble depuis l’ordinateur](xbox.fr.md#câble-ethernet-entre-un-ordinateur-windows-et-la-xbox).

## Afficher l’écran d’un ordinateur ou d’un téléphone

La vidéo est alors lue sur votre appareil, via son VPN, et la télé ne fait qu’afficher l’image.

- Un câble HDMI depuis un ordinateur est le plus simple.
- Sans câble : depuis Windows, appuyez sur [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), depuis un Mac utilisez la [recopie d’écran](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), depuis un téléphone utilisez la [recopie Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) ou la [recopie LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Tous les modèles ne prennent pas ces méthodes en charge.
- Recopiez tout l’écran. Le bouton de diffusion dans une vidéo demande à la télé de charger la vidéo elle-même, hors du VPN.
- Samsung conseille de désactiver le VPN si la recopie signale une erreur de réglage VPN. Dans ce cas, utilisez le câble. Certains services payants bloquent la recopie d’écran.

Le point d’accès d’un téléphone ne fonctionne pas dans ce cas : notre application mobile partage le VPN par adresse et port, et ces téléviseurs n’ont aucun champ pour les saisir.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
