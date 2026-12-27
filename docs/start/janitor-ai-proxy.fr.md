---
layout: guide
lang: fr
title: "Proxy pour Janitor AI : une adresse de modèle, pas un proxy réseau"
description: "Pourquoi les proxys IP:port ne conviennent pas à l’onglet Proxy de Janitor AI et quoi saisir à la place."
entrance: open
order: 6.5
---

# Proxy pour Janitor AI : une adresse de modèle, pas un proxy réseau

[English](janitor-ai-proxy.md)

Vous avez cherché un « proxy pour Janitor AI » et obtenu des adresses `IP:port`, ou vous avez collé l’adresse `127.0.0.1` de Proxy Workbench dans l’onglet **Proxy** de Janitor AI et reçu une erreur.

Dans Janitor AI (**API Settings → Proxy**), le mot **Proxy** désigne une **adresse d’API de modèle d’IA compatible avec OpenAI** (une URL `https://` d’un service de modèles comme OpenRouter), pas un proxy réseau HTTP ou SOCKS5.

1. Séparez l’accès réseau de l’URL du modèle. Si le site Janitor AI lui-même ne s’ouvre pas sur votre réseau, connectez d’abord votre navigateur en [un clic](connect.fr.md) dans Proxy Workbench. Ne collez **pas** `127.0.0.1` ni un proxy réseau dans les réglages de Janitor AI.
2. Choisissez un fournisseur officiel de modèles d’IA proposant une API de complétion de chat compatible avec OpenAI (par exemple [OpenRouter](https://openrouter.ai/) ou un autre service de confiance) et créez une clé API dans votre compte. Gardez cette clé privée.
3. Copiez le **Model Name** exact (identifiant du modèle) depuis la liste des modèles du fournisseur sans changer un seul caractère.
4. Dans un chat Janitor AI, ouvrez le menu → **API Settings → Proxy**, ajoutez une configuration et remplissez :
   - **Model Name** : l’identifiant exact du modèle de l’étape 3.
   - **Proxy URL** (API URL) : le point de terminaison de complétion de chat du fournisseur (pour OpenRouter : `https://openrouter.ai/api/v1/chat/completions`, sans rien de plus après).
   - **API Key** : votre clé API de l’étape 2.
5. Appuyez sur **Save Settings** et **rechargez l’onglet du navigateur** (`F5`). Sans rechargement, Janitor AI peut ignorer les nouveaux réglages.

## Si ça n’a pas marché

- **Erreur `401` ou `403`.** Collez de nouveau la clé API sans espaces en trop et vérifiez qu’elle est active dans le compte de votre fournisseur.
- **Erreur `404` ou modèle introuvable.** Vérifiez que l’URL se termine par `/chat/completions` (pour OpenRouter) et que l’identifiant du modèle correspond exactement à la page du fournisseur.
- **Erreur `429` (limite de requêtes).** Les offres gratuites de modèles imposent des limites strictes ; patientez un peu ou choisissez un autre identifiant de modèle.
- **Le site Janitor AI lui-même ne s’ouvre pas.** Consultez [ChatGPT et les autres services d’IA](ai-services.fr.md) ou [Un site ou une messagerie ne s’ouvre pas](site-does-not-open.fr.md). N’envoyez jamais de clés API payantes via des proxys gratuits non fiables ([Est-ce sûr ?](is-it-safe.fr.md)).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
