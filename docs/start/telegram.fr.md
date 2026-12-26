---
layout: guide
lang: fr
title: "Retrouver Telegram"
description: "Activez les messages Telegram sans serveur ni compte, tant que l’application fonctionne."
entrance: open
order: 7
---

# Retrouver Telegram

[English](telegram.md)

Sur un ordinateur, vous n’avez pas besoin de serveur. L’application lance un proxy web local sur `127.0.0.1` (MTProto/SOCKS5) et fait passer Telegram dans un TLS WebSocket vers le point d’entrée web officiel (`web.telegram.org`, [transports MTProto de Telegram](https://core.telegram.org/mtproto/mtproto-transports)), sans serveur appartenant à quelqu’un d’autre. Lorsqu’un contournement sans serveur est actif, elle achemine ce point d’entrée web par ce biais, et si les adresses web échouent pendant que le VPN est connecté, elle se rabat sur le VPN actif. Votre fournisseur peut voir cette adresse. Telegram chiffre lui-même vos messages, comme toujours. Cette méthode concerne les messages. Pour les appels, [connectez-vous en un clic](connect.fr.md) et activez [**Tout l’ordinateur**](whole-computer.fr.md). Vous préférez un proxy SOCKS5 vérifié ? Consultez [des proxys gratuits fonctionnels pour Telegram](free-telegram-proxy.fr.md).

**Le bouton qu’il vous faut : Activer pour Telegram**

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Solutions gratuites : sans serveur, Telegram** et **Telegram**.
3. Cliquez sur **Activer pour Telegram**. Quand le bouton devient **Ouvrir dans Telegram**, cliquez de nouveau dessus.
4. Telegram affiche une petite fenêtre au sujet d’un serveur proxy, avec l’adresse `127.0.0.1`. C’est votre ordinateur. Cliquez sur **Connecter le proxy** (« Connect Proxy »).
5. Vos discussions se mettent à jour au bout de quelques secondes.

<img src="../assets/screenshots/open/telegram-on.fr.webp" alt="Telegram est activé et le bouton Ouvrir dans Telegram est visible" width="440">

**À savoir.** Proxy Workbench ne vous demande jamais le code ni le mot de passe de votre compte Telegram.

Laissez l’application ouverte pendant que vous utilisez Telegram. Vous pouvez fermer sa page dans le navigateur : elle continue de fonctionner jusqu’à ce que vous quittiez l’application (sur Mac, dans le menu près de l’horloge ; sur Windows, avec **Quitter Proxy Workbench** dans le menu Démarrer). Après chaque démarrage de l’application, réactivez-la ici. Cette méthode concerne Telegram sur cet ordinateur uniquement.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md) et touchez **Se connecter**.
2. Attendez le message **Connecté** et regardez la ligne en dessous. Indique-t-elle un pays ? Telegram passe alors par un serveur. Ouvrez-le.
3. La ligne indique **Sans serveur** ? D’autres sites peuvent s’ouvrir, mais pas Telegram. Touchez **Pays**, choisissez un pays et reconnectez-vous : l’application utilisera alors uniquement des serveurs.

Sur un iPhone, choisissez l’une de [ces trois méthodes](phone-iphone.fr.md).

## Quand vous n’en avez plus besoin

Dans Telegram, ouvrez **Réglages → Avancé → Type de connexion** et choisissez **Désactiver le proxy**. Si vous supprimez Proxy Workbench sans faire cela, Telegram continuera à le chercher et ne se connectera pas.

## Si ça n’a pas marché

- **Telegram reste bloqué sur « Connexion ».** Dans l’application, cliquez sur **Désactiver**, puis de nouveau sur **Activer pour Telegram** et **Ouvrir dans Telegram**.
- **Telegram s’est arrêté après la fermeture de l’application ou le redémarrage de l’ordinateur.** Lancez l’application, revenez au même endroit et appuyez de nouveau sur **Activer pour Telegram**. Telegram se reconnecte tout seul. Vous pouvez aussi désactiver le proxy comme indiqué plus haut.
- **Rien ne fonctionne.** Votre réseau bloque peut-être aussi le site de Telegram. Dans ce cas, [connectez-vous en un clic](connect.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
