---
layout: guide
lang: fr
title: "VPN gratuit sur iPhone via Telegram Mini App"
description: "Comment notre page iPhone en un toucher fonctionne dans Safari et dans Telegram, pourquoi Safari s’ouvre avant l’application VPN, et quoi faire si Telegram est bloqué."
entrance: open
order: 14.8
---

# VPN gratuit sur iPhone via Telegram Mini App

[English](iphone-telegram.md)

Telegram ne peut pas activer un VPN sur un iPhone tout seul : Apple ne l’autorise qu’aux applications installées. Une Telegram Mini App ne peut même pas lancer une autre application directement, car Telegram ne la laisse ouvrir que des liens `http` et `https` ordinaires.

Notre [page VPN pour iPhone](https://proxyworkbench.com/iphone.fr.html) fonctionne à la fois directement dans Safari et comme Telegram Mini App, sans serveur ni backend de bot.

## Comment se connecter

1. Ouvrez la [page VPN pour iPhone](https://proxyworkbench.com/iphone.fr.html) (ou ouvrez-la depuis le bot du projet dans Telegram lorsqu’il sera publié).
2. Choisissez **Karing**, **Hiddify** ou **Happ**, et installez-la depuis l’App Store si vous ne l’avez pas encore.
3. Choisissez un pays (évitez le vôtre) ou laissez **All countries**.
4. Touchez **Add to Karing** (ou l’application choisie).
   - Dans **Safari**, le navigateur demande tout de suite d’ouvrir l’application.
   - Dans **Telegram**, Safari s’ouvre d’abord avec un seul bouton. Touchez **Open** ici, puis confirmez dans l’invite.
5. Confirmez l’ajout de l’abonnement dans l’application et appuyez sur le bouton de connexion. La première fois, l’iPhone demande d’autoriser la configuration VPN : touchez **Autoriser** et saisissez votre code.

Pour les captures d’écran étape par étape et le dépannage de chaque application, consultez [Un VPN gratuit sur iPhone sans ordinateur](iphone-without-computer.fr.md), le [tableau des cinq applications gratuites](iphone-apps.fr.md) et le [choix de la méthode pour iPhone](iphone.fr.md).

## Sécurité et confidentialité

- Des inconnus gèrent les serveurs gratuits et voient quels sites vous ouvrez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque par leur intermédiaire.
- **D’autres personnes créent les applications.** Vérifiez le nom du développeur dans l’App Store (Supernova Nebula LLC pour Karing, Holistic Resilience pour Hiddify, Flyfrog LLC pour Happ).
- **Rien n’est lu depuis Telegram.** Notre page ne charge aucun script externe depuis `telegram.org`. Lorsqu’elle s’ouvre dans Telegram, elle supprime immédiatement de l’adresse les données de lancement de Telegram (nom, identifiant de compte et langue), ne les lit jamais et n’envoie rien au projet. GitHub voit votre adresse IP lors du chargement de la page et de la liste de serveurs, comme n’importe quel site web.

## Telegram ne s’ouvre pas ?

Une Mini App ne peut pas se charger lorsque Telegram lui-même est bloqué. Ouvrez la [page VPN pour iPhone](https://proxyworkbench.com/iphone.fr.html) directement dans Safari, ou consultez [Proxy gratuit qui fonctionne pour Telegram](free-telegram-proxy.fr.md) pour des proxys SOCKS5 gratuits et le pont local sur ordinateur.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
