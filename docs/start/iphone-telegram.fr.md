---
layout: guide
lang: fr
title: "Configurer le VPN sur iPhone via Telegram"
description: "Gardez « Tous les pays » ou choisissez un pays. Confirmez l’importation dans sing-box. Sélectionnez le nouveau profil dans sing-box, activez le VPN et touchez « Autoriser ». Touchez « Vérifier le VPN » sur cette page pour connaître le pays vu par les sites."
entrance: open
order: 14.8
---

# Configurer le VPN sur iPhone via Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Dans une conversation privée, envoyez `/start` à un bot de confiance proposant la liste publique de Proxy Workbench. Si le bot ne propose qu’une Mini App, ouvrez-la depuis le menu ou passez directement par Safari.

[VPN gratuit sur iPhone](https://proxyworkbench.com/iphone.fr.html) · [Un VPN sur iPhone qui change de serveur tout seul](iphone-auto-switch.fr.md) · [Un proxy gratuit qui fonctionne pour Telegram](free-telegram-proxy.fr.md)

## VPN sur iPhone

[Mini App · Configurer le VPN](https://t.me/ProxyWorkbenchBot?startapp) · `/start` → iPhone · `/iphone`

1. **1. Installer l’application** · [Installer sing-box depuis l’App Store](https://apps.apple.com/app/id6785326793)
2. **Choisissez un pays** (`/country`) → **Ajouter à sing-box** → Safari.
3. Gardez **Tous les pays** ou touchez **Choisir un pays**. Touchez **Ajouter à sing-box**, puis **Ouvrir** et confirmez l’importation. Dans sing-box, touchez **Import**, puis **Create**.
4. La première fois, touchez **Install Network Extension** dans sing-box, puis **Autoriser**, et saisissez le code de votre iPhone. Sélectionnez le nouveau profil et touchez ▶︎. Sur la page de configuration, touchez **Vérifier le VPN**.

Désactivez le VPN dans sing-box. S’il se reconnecte, désactivez la connexion à la demande dans les réglages VPN.

QR. Sur l’autre téléphone, scannez le code dans l’app VPN. Le bot compte tous les serveurs qui ont répondu. Le profil en contient une sélection.

- Tous les pays · `iphone.json`
- Choisissez un pays · `servers/CC.json`
- Vérifié · Cette liste date de plus d’un jour. Touchez « Actualiser la liste », puis mettez le profil à jour dans sing-box.

**Ça ne marche pas ?** Actualisez la liste des serveurs, choisissez un autre pays et relancez la vérification. [Ça ne marche pas : que faire ?](it-does-not-work.fr.md) · [Un VPN gratuit sur iPhone sans ordinateur](iphone-without-computer.fr.md)

`/iphone` · `/android` · `/desktop` · `/country` · `/proxy` · `/check` · `/help` · `/share`

## Telegram · `/start …` · `/stop`

Pour un bot privé, envoyez `/start`, une espace puis le code d’invitation à usage unique. Le lien transite par Telegram et contient la clé. Gardez-le pour vous. Le bot fonctionne jusqu’à 8 heures tant que l’ordinateur du propriétaire reste allumé. Avec `/stop`, vous ne recevez plus de liens. Seul le propriétaire peut révoquer une clé déjà reçue.

[Proxy Workbench · Telegram (EN/RU)](../../packaging/community/telegram-bot.md)

Des inconnus gèrent ces serveurs gratuits et voient quels sites vous consultez. Ne saisissez pas de mot de passe et n’accédez pas à votre compte bancaire via ces serveurs. Nous ne contrôlons pas ces apps. Cette page ne lit ni votre nom sur Telegram ni votre numéro de téléphone.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
