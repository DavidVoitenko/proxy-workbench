---
layout: guide
lang: fr
title: "ChatGPT et les autres services d’IA ne s’ouvrent pas"
description: "Choisissez les services dont vous avez besoin. L’application cherche une adresse qui les accepte et se connecte."
entrance: open
order: 6
---

# ChatGPT et les autres services d’IA ne s’ouvrent pas

[English](ai-services.md)

Un service d’IA peut afficher sa page, puis refuser votre pays ou votre adresse. L’application vérifie chaque service selon ses propres règles. Une page qui indique « non disponible dans votre pays » ne compte donc pas comme un accès réussi. L’application connaît ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney et Mistral.

**Le bouton qu’il vous faut : Trouver une solution et se connecter**

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Pour les services d’IA : ChatGPT, Claude, Gemini**.
3. Choisissez seulement les services dont vous avez besoin, puis cliquez sur **Vérifier d’ici**. Si chacun indique **fonctionne**, le problème ne vient pas du réseau.
4. Cliquez sur **Trouver une solution et se connecter**. L’application essaie d’abord vos propres serveurs et vous demande votre accord avant d’utiliser ceux d’inconnus.
5. Attendez **Vous êtes connecté** ou **Activé, sans serveur**, puis ouvrez le service et connectez-vous comme d’habitude.

Une fois que vous avez accepté les serveurs publics, l’application lit aussi `opens.json` à côté de la liste des serveurs (une fois toutes les trois heures au maximum, ignoré s’il a plus de 24 heures). Sous ChatGPT, Claude, Gemini et Copilot, elle indique combien de pays les acceptent, par exemple **S’ouvre dans 53 pays sur 55**. Quand un pays choisi refuse l’un de vos services, elle propose d’autres pays et affiche un bouton pour changer de pays. Pendant une recherche, les pays où tous les services choisis se sont ouverts sont essayés en premier, ceux dont le résultat est inconnu ensuite, et ceux qui refusent en dernier. Chaque serveur est tout de même vérifié avant d’être utilisé, et un pays que vous avez choisi passe toujours en premier.

<img src="../assets/screenshots/open/ai-services.fr.webp" alt="La liste des services d’IA et le résultat de la vérification" width="440">

## Sur un téléphone Android

1. Dans [Workbench VPN](phone-android.fr.md), touchez **Plus**, puis **Pour les services d’IA**.
2. Choisissez les services dont vous avez besoin. L’application cherche un serveur qui vous donne accès à tous ces services, puis se connecte.

## Que signifient les résultats

- **Fonctionne.** Le service accepte cette adresse. L’application ne se connecte pas à votre compte et ne peut donc pas voir ses limites.
- **Indisponible dans le pays de cette adresse.** Il vous faut un serveur dans un autre pays.
- **Refuse cette adresse.** Le pays convient, mais le service a bloqué cette adresse précise. Une autre peut fonctionner.
- **Le service lui-même est en panne.** Attendez et réessayez.
- **Résultat incertain.** Ouvrez le service dans le navigateur pour vérifier.

**À savoir.** Changer de pays ne modifie pas les conditions du service, qui peut limiter un compte. OpenAI et Anthropic publient leurs listes de pays : [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Si ça n’a pas marché

- **« Ces sites ne se sont ouverts par aucune solution disponible. »** Choisissez moins de services et réessayez. Le message indique ceux qui ont refusé.
- **L’application indique « fonctionne », mais le navigateur demande si vous êtes un humain.** Confirmez-le vous-même dans le navigateur. L’application ne le fait jamais à votre place.
- **Ça fonctionnait, puis ça s’est arrêté.** Le service a bloqué l’adresse. Cliquez de nouveau sur **Trouver une solution et se connecter**.
- **Cela arrive souvent.** Ces services bloquent beaucoup d’adresses gratuites. [Votre propre proxy](own-proxy.fr.md) est plus stable et garde la même adresse.
- **Vous préférez le terminal.** Avec le paquet Python, `proxy-workbench unblock check` vérifie depuis votre réseau (et affiche les mêmes totaux par pays et les mêmes suggestions quand un fichier `opens.json` récent est enregistré), et `proxy-workbench unblock up --auto --for chatgpt --system-proxy` cherche une solution et connecte le navigateur. Pour tous les services, écrivez `ai`. Avec l’installateur Windows, la commande est `proxy-workbench-cli`.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
