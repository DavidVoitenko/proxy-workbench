---
layout: guide
lang: fr
title: "VPN gratuit pour étudiants sur appareils personnels"
description: "Ouvrez les ressources d’étude publiques sur votre ordinateur portable ou téléphone personnel sans compte ni carte bancaire, en respectant le règlement du campus."
entrance: open
order: 68
---

# VPN gratuit pour étudiants sur appareils personnels

[English](free-vpn-for-students.md)

Proxy Workbench est gratuit, open source et ne demande ni compte ni carte bancaire : les étudiants peuvent donc l’utiliser sur leurs ordinateurs et téléphones personnels là où les règles locales le permettent. Sur un ordinateur géré par une école ou une université, respectez la politique du campus et demandez au service informatique d’examiner les sites d’étude bloqués au lieu de contourner les filtres.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment l’utiliser sans risque pour étudier

1. Vérifiez d’abord les règles réseau de votre école ou université ([Au travail](use-at-work.fr.md), [Enseignants et bibliothécaires](teachers-and-libraries.fr.md)).
2. Pour les revues et articles scientifiques, essayez d’abord l’accès officiel : le proxy de votre bibliothèque, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/), ou les copies légales en libre accès via [Unpaywall](https://unpaywall.org/).
3. Sur votre appareil personnel, téléchargez Proxy Workbench depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html) (ou chargez l’[extension de navigateur](extension.fr.md) si vous avez seulement besoin du navigateur).
4. Si vous utilisez aussi un VPN universitaire, laissez **Tout l’ordinateur** désactivé et placez les portails du campus et les domaines de la bibliothèque dans **Tous sauf** ([guide VPN universitaire](university-vpn.fr.md)).
5. Cliquez sur **Se connecter** pour les pages de référence publiques et sur **Se déconnecter** avant d’accéder à vos examens, au portail du campus, à votre messagerie ou à votre banque.

Ne saisissez jamais de mots de passe ou d’identifiants d’examen et n’envoyez pas de documents personnels via les serveurs gratuits d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)). Pour les comptes et les cours du quotidien, [votre propre serveur](own-server.fr.md) est plus stable et réservé à vous seul.

## Puis-je l’utiliser en même temps qu’un VPN universitaire ?

Oui, en mode navigateur uniquement. Laissez **Tout l’ordinateur** désactivé, ajoutez tous les domaines de l’université dans **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Tous sauf**, cliquez sur **Enregistrer** et laissez **Toujours masquer mon adresse** désactivé ([guide pas à pas](university-vpn.fr.md)).

## Que faire si un site d’étude est bloqué sur un ordinateur de l’université ?

Ne contournez pas les filtres sur un poste géré par l’école ou l’université. Envoyez l’adresse exacte et le nom du cours au support informatique ou au bibliothécaire en utilisant le modèle prêt à l’emploi disponible dans [Un site est bloqué sur un réseau scolaire ou universitaire](school-or-university-block.fr.md).

## Est-il sûr de passer un examen ou de se connecter au portail du campus via des serveurs gratuits ?

Non. Les serveurs gratuits appartiennent à des inconnus qui peuvent voir votre adresse IP et le nom des sites que vous visitez. Déconnectez-vous toujours ou placez les domaines du campus dans **Tous sauf** avant de vous identifier.

## Si ça n’a pas marché

- **Le portail du campus refuse la connexion.** Ajoutez tous les sous-domaines de l’université dans **Tous sauf**, enregistrez et rechargez la page.
- **Un ordinateur portable géré bloque l’installation ou les réglages de proxy.** Demandez au service informatique du campus au lieu de contourner les règles de l’appareil.
- **Le Wi-Fi du campus demande de s’identifier.** Ouvrez n’importe quelle page normale dans le navigateur et identifiez-vous d’abord ; l’application reprend ensuite la recherche.
- **Le réseau autorise uniquement des sites approuvés.** Voyez ce qui fonctionne encore dans [Seuls les sites approuvés s’ouvrent](allowed-sites-only.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
