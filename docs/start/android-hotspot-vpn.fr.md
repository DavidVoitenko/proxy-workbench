---
layout: guide
lang: fr
title: "Le point d’accès Android ne partage pas le VPN"
description: "Pourquoi un point d’accès Android classique contourne le VPN, et comment partager Workbench VPN avec un ordinateur portable, une tablette, une télé ou une console."
entrance: open
order: 2.2
---

# Le point d’accès Android ne partage pas le VPN

[English](android-hotspot-vpn.md)

Par défaut, Android envoie le trafic du point d’accès directement vers votre opérateur mobile et ignore toute application VPN ([point d’accès Android](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). C’est pourquoi les appareils reliés à votre point d’accès voient votre adresse habituelle. Pour les faire passer par le VPN, activez **Partager le VPN** dans **Workbench VPN**.

Quand votre point d’accès est actif, **Workbench VPN** affiche cette ligne sur l’écran principal : **« Vous partagez votre connexion. Ces appareils passent hors du VPN. »**

**Le bouton qu’il vous faut : Partager le VPN** (sur Android)

## Comment partager le VPN sur Android

1. Connectez **Workbench VPN** par un serveur. Le mode sans serveur ne peut pas partager.
2. Activez le point d’accès du téléphone, ou connectez les deux appareils au même réseau Wi-Fi.
3. Sur la page principale, touchez **Partager le VPN avec un téléviseur** (ou ouvrez **Plus → Partager le VPN**) et touchez **Activer le partage**. Un code QR ainsi que les lignes **Adresse** et **Port** s’affichent (en général le port `8899`).
4. Connectez l’autre appareil au même point d’accès ou Wi-Fi et configurez-le :
   - **Téléphone ou tablette :** pointez la caméra vers le code QR. Une page de réglage s’ouvre avec les étapes et des boutons pour copier. Sur iPhone et iPad, ouvrez **Réglages → Wi-Fi → i → Configurer le proxy → Automatique** avec l’adresse `/proxy.pac` affichée sur cette page. Sur un autre téléphone Android avec **Workbench VPN**, touchez **Se connecter via ce téléphone**.
   - **Ordinateur, télé ou console :** ouvrez les réglages réseau, choisissez proxy manuel, puis saisissez l’**Adresse** et le **Port** affichés sur le téléphone. Laissez le nom d’utilisateur et le mot de passe vides.
5. Quand l’autre appareil ouvre vraiment un site via le proxy, le premier téléphone demande si c’est le vôtre. Touchez **Oui**.

Ouvrir la page de réglage ou `/proxy.pac` ne déclenche pas la demande d’autorisation. Chaque appareil autorisé reste accepté uniquement pour cette session.

## Ce qui passe par le VPN

- Via un réglage proxy (ordinateur, iPhone, iPad, télé, console) : navigateurs, vidéo et téléchargements passent par le téléphone (TCP uniquement). La plupart des jeux en ligne en UDP et les applications qui ignorent le proxy le contournent.
- **Sur un autre téléphone Android avec Workbench VPN :** toutes les applications passent par le premier téléphone, y compris les appels et les jeux en UDP si le serveur actif prend en charge UDP.
- **Android TV ou boîtier TV :** il vaut mieux installer [Workbench VPN directement sur la télé](android-tv.fr.md).

Plus de détails et dépannage : [Télé, console ou routeur : depuis un téléphone Android](tv-console-router.fr.md#depuis-un-téléphone-android).

## Quand vous avez terminé

1. Touchez **Déconnecter** à côté d’un seul appareil, ou **Arrêter le partage** sur Android pour tout arrêter. Le partage s’arrête aussi tout seul si le VPN ou le Wi-Fi se coupe.
2. Sur l’autre appareil, remettez le proxy manuel ou automatique sur **Désactivé**, sinon il n’aura plus Internet.

N’ouvrez pas votre banque et ne saisissez pas de mots de passe via des serveurs gratuits d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

Pour un second téléphone, un ordinateur relié par câble USB, l’utilisation du téléphone comme proxy ou les trois méthodes avec un iPhone, consultez [Partager le VPN d’un téléphone avec un autre téléphone ou un ordinateur](share-from-phone.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
