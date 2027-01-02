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

Proxy Workbench lance un proxy web local sur `127.0.0.1` pour MTProto et SOCKS5. Vous n’avez pas besoin de votre propre serveur. Le proxy utilise un WebSocket TLS vers le point d’entrée web officiel `web.telegram.org` ([transports MTProto de Telegram](https://core.telegram.org/mtproto/mtproto-transports)). Si un contournement sans serveur est actif, la connexion web passe par ce contournement.

**Qui voit votre adresse ?** Ce mode peut se connecter directement à Telegram. Si une adresse web échoue, le proxy essaie d’autres adresses Telegram. Il peut tenter une connexion directe vers un centre de données Telegram avant d’utiliser un VPN connecté. Votre fournisseur peut voir la destination et Telegram peut voir votre adresse IP. Si vous devez masquer votre adresse ou passer des appels, laissez ce proxy désactivé, [connectez le VPN](connect.fr.md) et activez [**Tout l’ordinateur**](whole-computer.fr.md).

Pour une adresse SOCKS5 vérifiée, consultez [des proxys gratuits pour Telegram](free-telegram-proxy.fr.md). Pour un proxy serveur destiné à une autre application, consultez [WhatsApp](whatsapp.fr.md) ou [Signal](signal.fr.md).

**Le bouton qu’il vous faut : Activer pour Telegram**

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Solutions gratuites : sans serveur, Telegram** et **Telegram**.
3. Cliquez sur **Activer pour Telegram**. Quand le bouton devient **Ouvrir dans Telegram**, cliquez de nouveau dessus.
4. Telegram affiche une petite fenêtre pour un serveur proxy, avec l’adresse `127.0.0.1`. C’est votre ordinateur. Cliquez sur **Connecter le proxy** (« Connect Proxy »).
5. Vos discussions se mettent à jour au bout de quelques secondes.

<img src="../assets/screenshots/open/telegram-on.fr.webp" alt="Telegram est activé et le bouton Ouvrir dans Telegram est visible" width="440">

**À savoir.** Proxy Workbench ne vous demande jamais le code ni le mot de passe de votre compte Telegram.

Laissez l’application ouverte pendant que vous utilisez Telegram. Vous pouvez fermer sa page dans le navigateur : l’application continue de fonctionner jusqu’à ce que vous la quittiez (sur Mac, dans le menu près de l’horloge ; sur Windows, avec **Quit Proxy Workbench** (« Quitter Proxy Workbench ») dans le menu Démarrer). Après chaque démarrage de l’application, réactivez l’option ici. Cette méthode concerne Telegram sur cet ordinateur uniquement.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md) et touchez **Se connecter**.
2. Attendez le message **Connecté** et regardez la ligne en dessous. Indique-t-elle un pays ? Telegram passe alors par un serveur. Ouvrez Telegram.
3. La ligne indique **Sans serveur** ? D’autres sites peuvent s’ouvrir, mais Telegram peut rester bloqué. Touchez **Pays**, choisissez un pays et reconnectez-vous : l’application utilisera alors uniquement des serveurs.

Sur un iPhone, choisissez l’une de [ces trois méthodes](phone-iphone.fr.md).

## Quand vous n’en avez plus besoin

Dans Telegram, ouvrez **Réglages → Avancé → Type de connexion** et choisissez **Désactiver le proxy**. Si vous supprimez Proxy Workbench sans faire cela, Telegram continuera à le chercher et ne se connectera pas.

## Si ça n’a pas marché

- **Une discussion s’ouvre alors qu’une autre reste bloquée sur « Connexion ».** Telegram utilise plusieurs adresses. Attendez la tentative suivante et vérifiez si de nouveaux messages arrivent. Si ce n’est pas le cas, désactivez le proxy dans Telegram et essayez le VPN.
- **Telegram reste bloqué sur « Connexion ».** Dans l’application, cliquez sur **Désactiver**, puis de nouveau sur **Activer pour Telegram** et **Ouvrir dans Telegram**.
- **Telegram s’est arrêté après la fermeture de l’application ou le redémarrage de l’ordinateur.** Lancez l’application, revenez au même endroit et appuyez de nouveau sur **Activer pour Telegram**. Telegram se reconnecte tout seul. Vous pouvez aussi désactiver le proxy comme indiqué plus haut.
- **Rien ne fonctionne.** Votre réseau bloque peut-être aussi le site de Telegram. Dans ce cas, [connectez-vous en un clic](connect.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
