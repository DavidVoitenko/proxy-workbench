---
layout: guide
lang: fr
title: "Messages et appels WhatsApp"
description: "Réparez les appels WhatsApp via un VPN avec UDP, ou lancez le proxy officiel WhatsApp pour les messages."
entrance: open
order: 30
---

# Messages et appels WhatsApp

[English](whatsapp.md)

Les messages WhatsApp ne partent pas, ou les appels audio et vidéo restent bloqués sur reconnexion et coupent.

## Appels et messages sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md), touchez **Usage : tout**, puis choisissez **Appels** pour que l’application sélectionne des serveurs qui laissent passer l’UDP avec un délai faible et régulier.
2. Touchez **Se connecter** et assurez-vous que la connexion passe par un serveur, et non par **Sans serveur**.
3. Si les appels saccadent encore, ouvrez **Plus** → **Jeux et appels** et touchez **Trouver un serveur de jeu** pour comparer les temps de réponse UDP.

## Appels et messages sur un ordinateur

1. Ouvrez Proxy Workbench, choisissez **Internet**, cliquez sur **Se connecter** et activez **Tout l’ordinateur** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)).
2. Les appels WhatsApp ont besoin des ports UDP et TCP 3478, 3480 et 3484 ([FAQ appels WhatsApp](https://faq.whatsapp.com/1318057905455179)). Un proxy limité au navigateur ne transmet pas les appels.

## Proxy pour les messages sans VPN sur le téléphone

1. Sur un ordinateur Linux avec Docker, utilisez `proxy-workbench whatsapp-proxy`. Vérifiez le plan (`plan`), contrôlez l’image, puis démarrez le proxy (`start`) et affichez les instructions (`guide`) ([Guide du proxy WhatsApp](../gateway/whatsapp-proxy.md)).
2. Utilisez un réseau de confiance. Toute personne pouvant atteindre les ports ouverts peut utiliser le proxy. Sur votre téléphone, ouvrez Paramètres WhatsApp → Stockage et données → Proxy et saisissez l’adresse ([FAQ proxy WhatsApp](https://faq.whatsapp.com/520504143274092)).

Le proxy intégré de WhatsApp transporte les textes et les médias, pas les appels audio ou vidéo. Les messages restent chiffrés de bout en bout par WhatsApp.

## Si ça n’a pas marché

- Les appels ne cessent de se reconnecter. Certains serveurs gratuits bloquent ou perdent l’UDP. Cliquez sur **Un autre serveur** ou choisissez un pays plus proche. Pour des appels réguliers, [votre propre serveur](own-server.fr.md) est plus stable.
- WhatsApp Web fonctionne, mais pas l’application de bureau. Vérifiez que **Tout l’ordinateur** est activé.
- Les messages s’arrêtent après l’arrêt du proxy Docker. Désactivez le réglage proxy dans WhatsApp.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
