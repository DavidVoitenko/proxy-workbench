---
layout: guide
lang: fr
title: "ChatGPT et les autres services d’IA ne s’ouvrent pas"
description: "Choisissez les services dont vous avez besoin. L’application cherche une adresse qui les accepte et se connecte."
entrance: open
order: 5
---

# ChatGPT et les autres services d’IA ne s’ouvrent pas

[English](ai-services.md)

Un service d’IA peut afficher sa page, puis refuser votre pays ou votre adresse. L’application vérifie chaque service selon ses propres règles. Une page qui indique « non disponible dans votre pays » ne compte donc pas comme un accès réussi. Elle connaît ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney et Mistral.

**Le bouton qu’il vous faut : Trouver une solution et se connecter**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html), puis [ouvrez-la sans risque](../download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Ouvrir les services d’IA**.
3. Cochez les services dont vous avez besoin, et seulement ceux-là. Plus vous en choisissez, plus il est difficile de trouver une seule adresse qui les ouvre tous.
4. Cliquez sur **Vérifier depuis ici**. Si chaque service indique **Fonctionne**, le problème ne vient pas du réseau et vous n’avez rien d’autre à faire.
5. Cliquez sur **Trouver une solution et se connecter**. L’application essaie d’abord vos propres serveurs et vous demande votre accord avant d’utiliser ceux d’inconnus.
6. Attendez que chaque service choisi indique **Fonctionne**, puis ouvrez-le et connectez-vous comme d’habitude.

<img src="../assets/screenshots/open/ai-services.webp" alt="La liste des services d’IA et le résultat de la vérification" width="440">

## Que signifient les résultats

- **Fonctionne.** Le service accepte cette adresse. L’application ne se connecte pas à votre compte et ne peut donc pas voir ses limites.
- **Indisponible dans le pays associé à cette adresse.** Il vous faut un serveur dans un autre pays.
- **Cette adresse est refusée.** Le pays convient, mais le service a bloqué cette adresse précise. Une autre peut fonctionner.
- **Le service lui-même est en panne.** Attendez et réessayez.
- **Résultat incertain.** Ouvrez le service dans le navigateur pour vérifier.

**À savoir.** Changer de pays ne modifie pas les conditions du service, qui peut limiter un compte. OpenAI et Anthropic publient leurs listes de pays : [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Si ça n’a pas marché

- **« Aucun serveur n’a ouvert tous les sites nécessaires. »** Cochez moins de services et réessayez. La liste indique lequel a refusé la connexion.
- **L’application indique « Fonctionne », mais le navigateur demande si vous êtes un humain.** Confirmez-le vous-même dans le navigateur. L’application ne le fait jamais à votre place.
- **Ça fonctionnait, puis ça s’est arrêté.** Le service a bloqué l’adresse. Cliquez de nouveau sur **Trouver une solution et se connecter**.
- **Cela arrive souvent.** Ces services bloquent beaucoup d’adresses gratuites. [Votre propre serveur ou proxy](i-have-a-key.fr.md) est plus stable et garde la même adresse.
- **Vous préférez le terminal.** `proxy-workbench unblock check` vérifie depuis votre réseau et `proxy-workbench unblock up --auto --for chatgpt` cherche une solution. Pour tous les services, écrivez `ai`.
