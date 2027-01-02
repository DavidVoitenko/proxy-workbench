---
layout: guide
lang: fr
title: "Gemini est indisponible même avec un VPN"
description: "Vérifiez étape par étape l’adresse du serveur, les cookies du navigateur et le pays du compte Google."
entrance: open
order: 28
---

# Gemini est indisponible même avec un VPN

[English](gemini.md)

Google Gemini indique qu’il n’est pas disponible dans votre pays ou refuse de s’ouvrir même lorsque votre VPN est connecté.

## Ce qu’il faut vérifier étape par étape

1. Sur un ordinateur, ouvrez **Toutes les méthodes et réglages**, puis **Pour les services d’IA : ChatGPT, Claude, Gemini**, cochez Gemini et cliquez sur **Trouver une solution et se connecter** ([ChatGPT et les autres services d’IA ne s’ouvrent pas](ai-services.fr.md)). Sur Android, ouvrez **Plus** → **Pour les services d’IA** et choisissez Gemini.
2. Vérifiez le pays que voient les sites sur la [page de vérification de la connexion](https://proxyworkbench.com/vpn-check.fr.html) et comparez-le aux [pays compatibles avec Gemini](https://support.google.com/gemini/answer/13594961) selon Google.
3. Ouvrez `gemini.google.com` dans une nouvelle fenêtre privée pour tester sans cookies enregistrés.
4. Vérifiez le pays de votre compte Google, la condition d’âge et le profil de paiement. Google vérifie le pays associé au compte ainsi que les règles d’un compte professionnel, scolaire ou Family Link, pas seulement votre adresse IP. Si vous avez déménagé définitivement et que le pays indiqué est faux, consultez le [formulaire d’association de pays Google](https://policies.google.com/country-association-form).
5. Si vous utilisez l’application mobile Gemini, notez que la liste des pays compatibles peut différer de celle de la version web et dépend aussi du pays de votre compte Google Play.

Les serveurs publics gratuits sont souvent bloqués par Google ou signalés pour vérification. Ne saisissez pas votre mot de passe Google sur des serveurs gérés par des inconnus ([Est-ce sûr ?](is-it-safe.fr.md)) ; pour vous connecter régulièrement à votre compte, utilisez [votre propre serveur](own-server.fr.md) ou [votre propre proxy](own-proxy.fr.md).

## Si ça n’a pas marché

- Le serveur est refusé. Essayez **Autre serveur** ou choisissez un autre pays dans **Pour les services d’IA**.
- Compte professionnel, scolaire ou géré. Un administrateur peut désactiver Gemini quel que soit l’endroit où vous vous trouvez ou votre VPN.
- Google demande de prouver que vous êtes humain. Effectuez la vérification vous-même dans le navigateur. Proxy Workbench ne la résout jamais à votre place.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
