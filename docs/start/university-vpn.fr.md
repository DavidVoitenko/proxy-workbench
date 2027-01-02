---
layout: guide
lang: fr
title: "VPN universitaire et Proxy Workbench ensemble"
description: "Gardez le VPN du campus actif pour les sites de l’université pendant que Proxy Workbench ouvre les autres sites dans le navigateur."
entrance: open
order: 38
---

# VPN universitaire et Proxy Workbench ensemble

[English](university-vpn.md)

Vous avez besoin de garder votre VPN universitaire actif pour les portails du campus et les revues de la bibliothèque, tout en ouvrant d’autres sites via Proxy Workbench sans que les deux VPN ne se gênent.

1. Vérifiez d’abord les règles réseau de votre université ([Puis-je utiliser Proxy Workbench au travail ?](use-at-work.fr.md)). Connectez votre VPN universitaire comme d’habitude.
2. Ouvrez Proxy Workbench et allez dans **Internet → Toutes les méthodes et réglages → Choisir les sites passant par la connexion**.
3. Choisissez **Navigateur et la plupart des programmes** et laissez **Tout l’ordinateur** désactivé. Ainsi Proxy Workbench utilise le proxy système et laisse le tunnel de l’université intact.
4. Choisissez **Tous sauf**, saisissez les domaines de votre université un par ligne (portail, messagerie, bibliothèque) et cliquez sur **Enregistrer**. Ces sites passent directement par le VPN universitaire.
5. Revenez dans **Internet** et cliquez sur **Se connecter**. Si vous avez essayé **Tout l’ordinateur** et que vous avez vu un conflit, cliquez sur **Connecter seulement le navigateur**. Si un bandeau vous avertit qu’un autre VPN est actif, cliquez sur **Indiquer les sites du travail** pour vérifier votre liste.

Laissez **Toujours masquer mon adresse** désactivé tant que vous utilisez des exceptions de sites : quand cette option est active, les exceptions sont ignorées.

Ne faites jamais passer vos comptes universitaires, vos examens ou vos ressources internes par les serveurs gratuits d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)). Sur Windows et Linux, vous pouvez aussi exclure une application de bureau dans **Programmes sans VPN** ([Faire passer un programme par le VPN](one-program.fr.md)) ; sur macOS, utilisez la liste de sites ci-dessus.

## Si ça n’a pas marché

- **Le portail du campus redemande de se connecter ou refuse l’adresse.** Ajoutez tous les sous-domaines de l’université dans **Tous sauf**, enregistrez et rechargez la page.
- **Votre VPN universitaire bloque la modification du proxy local.** Contactez le support informatique du campus. N’essayez pas de contourner les règles réseau de votre établissement.
- **Le conflit persiste.** Suivez [Garder un autre VPN actif pendant la navigation](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) ou consultez [Connecté, mais rien ne s’ouvre](connected-but-nothing-opens.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
