---
layout: guide
lang: fr
title: "Partager le VPN d’un téléphone avec un autre téléphone ou un ordinateur"
description: "Envoyez un VPN Android vers un second téléphone, par câble USB ou en proxy, plus trois solutions qui fonctionnent avec un iPhone."
entrance: open
order: 2.25
---

# Partager le VPN d’un téléphone avec un autre téléphone ou un ordinateur

[English](share-from-phone.md)

Vous avez un VPN actif sur votre téléphone et vous voulez le partager avec un second téléphone ou un ordinateur, ou vous avez essayé de partager depuis un iPhone sans succès.

## D’un téléphone Android vers un second téléphone

1. Sur le premier téléphone Android, connectez Workbench VPN via un serveur. Le mode direct sans serveur ne permet pas le partage.
2. Activez le point d’accès du téléphone, ou connectez les deux téléphones au même réseau Wi-Fi (pas un Wi-Fi invité).
3. Ouvrez **Plus → Partager le VPN** et touchez **Activer le partage**. Un code QR, l’**Adresse** et le **Port** (généralement `8899`) apparaissent.
4. Sur le second téléphone, scannez le code QR :
   - Android avec Workbench VPN : touchez **Se connecter via ce téléphone**. Toutes les applications passent par le premier téléphone, y compris les appels et les jeux en UDP quand le serveur prend en charge l’UDP.
   - iPhone : ouvrez la page de configuration, copiez l’adresse `/proxy.pac`, puis ouvrez Réglages → Wi-Fi → i → Configurer le proxy → Automatique et collez-la dans URL (ou saisissez manuellement l’**Adresse** et le **Port**).
   - Android sans l’application : ouvrez les réglages de ce réseau Wi-Fi, choisissez un proxy manuel et saisissez l’**Adresse** et le **Port**.
5. Essayez d’ouvrir un site sur le second téléphone. Touchez **Oui** sur le premier téléphone Android, puis rechargez la page sur le second.

Avec un proxy manuel ou `/proxy.pac`, les applications qui ignorent le proxy peuvent exposer votre adresse. Rétablissez les anciens réglages proxy quand vous avez terminé.

## D’un téléphone Android vers un ordinateur en USB ou en Wi-Fi

Par défaut, le [point d’accès et le partage USB Android](https://support.google.com/android/answer/9059108) contournent les applications VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Utilisez plutôt **Partager le VPN** :

1. Connectez Workbench VPN via un serveur sur le téléphone Android.
2. Pour un câble USB (Windows, Linux, ou macOS si l’Ethernet USB est pris en charge), branchez un câble de données et activez d’abord le partage de connexion USB dans les paramètres réseau Android. En sans-fil, activez le point d’accès ou utilisez le même Wi-Fi.
3. Ouvrez **Plus → Partager le VPN** et touchez **Activer le partage**. L’application affiche l’**Adresse** locale, le **Port** (généralement `8899`) et le lien `/proxy.pac`.
4. Sur l’ordinateur, indiquez cette URL `/proxy.pac` ou saisissez manuellement l’**Adresse** et le **Port** HTTP/HTTPS (identifiant et mot de passe vides) : Windows (Paramètres → Réseau et Internet → Proxy), macOS (Réglages Système → Réseau → Détails → Proxys), les paramètres réseau de Linux, ou un seul programme.
5. Ouvrez n’importe quel site sur l’ordinateur et touchez **Oui** sur le téléphone Android.

Seules les applications qui utilisent le proxy envoient leur trafic TCP par le téléphone. Les jeux en UDP et les applications qui ignorent le proxy peuvent exposer votre adresse. Rétablissez l’ancien réglage proxy quand vous avez terminé. Si le partage s’arrête, le téléphone essaie de le reprendre dès que le VPN revient. Une nouvelle adresse de point d’accès peut demander une nouvelle autorisation.

## Trois solutions si vous avez un iPhone

Le [Partage de connexion](https://support.apple.com/en-us/111785) iOS partage directement les données mobiles et ne partage pas la connexion des applications VPN tierces avec les autres appareils. Utilisez plutôt l’une de ces trois solutions :

1. Activez le Partage de connexion sur l’iPhone uniquement pour Internet, et lancez [Proxy Workbench sur l’ordinateur](connect.fr.md) ou [Workbench VPN sur Android](phone-android.fr.md).
2. Lancez [Proxy Workbench sur un ordinateur](phone-iphone.fr.md) sur le même Wi-Fi et partagez le VPN avec l’iPhone et les autres appareils (ou utilisez une [passerelle domestique sur Linux](home-gateway.fr.md)).
3. Configurez une connexion vers [votre propre serveur](i-have-a-key.fr.md) sur un [routeur](home-router.fr.md), puis vérifiez la connexion sur chaque appareil.

## Si ça n’a pas marché

- Le téléphone Android ne demande pas d’autorisation. Activez le partage USB ou le point d’accès avant de toucher **Activer le partage**, et évitez les réseaux Wi-Fi invités qui isolent les appareils.
- Plus d’Internet après l’arrêt. Rétablissez les anciens réglages proxy sur le second téléphone ou l’ordinateur.
- Note de confidentialité. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque sur des serveurs gratuits gérés par des inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
