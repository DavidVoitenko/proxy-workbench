---
layout: guide
lang: fr
title: "Seuls les sites autorisés s’ouvrent"
description: "Vérifiez si votre réseau ne laisse passer que certains sites et découvrez ce que vous pouvez essayer."
entrance: both
order: 3
---

# Seuls les sites autorisés s’ouvrent

[English](allowed-sites-only.md)

Certains réseaux n’ouvrent que les sites d’une liste autorisée, par exemple les banques, les services publics et quelques grandes entreprises du pays. Les autres sites ne répondent pas, pas plus que les serveurs ordinaires. Cela arrive surtout sur les réseaux mobiles.

**Personne ne peut garantir une solution pour sortir d’un tel réseau, pas même cette application.** Cela dépend de l’opérateur et de la région, et la situation peut changer en une journée.

Quand seuls quelques sites restent accessibles, personne ne peut sortir de ce réseau.

**Le bouton qu’il vous faut : Vérifier si seuls les sites autorisés s’ouvrent ici**

## Sur un téléphone Android

Notre application [Workbench VPN](phone-android.fr.md) vérifie le réseau du téléphone lui-même. Vous n’avez pas besoin d’un ordinateur.

1. Désactivez le Wi-Fi et tout autre VPN : le téléphone utilise maintenant l’internet mobile.
2. Ouvrez l’application et touchez **Plus**, puis **Réseaux restreints**.
3. Touchez **Vérifier**.
4. Lisez la réponse. Elle reste aussi visible sur la page d’accueil.
   - **« Réseau ordinaire ».** Touchez **Accueil**, puis **Se connecter** : le bouton suffit.
   - **« Seuls les sites autorisés s’ouvrent ici ».** Passez à l’étape 5.
   - **Pas de réponse claire.** Vérifiez vous-même : si le site de votre banque s’ouvre, mais pas `wikipedia.org` ni `github.com`, passez à l’étape 5.
5. Connectez-vous à un autre réseau, par exemple au Wi-Fi de la maison, puis touchez **Se connecter**.
6. Vous n’avez pas d’autre réseau ? Touchez **Se connecter** ici même. L’application essaie les serveurs qu’elle a enregistrés à l’avance.

**Préparer à l’avance.** La même page indique le nombre de serveurs dans la réserve et la date de son renouvellement. Le bouton **Préparer** la constitue tout de suite : faites-le sur un réseau ordinaire. L’application la renouvelle aussi automatiquement : autorisez une fois les serveurs gratuits avec **Compris, se connecter**, puis ouvrez l’application de temps en temps en Wi-Fi. Une fois par jour, elle renouvelle sa réserve, jusqu’à 100 serveurs actifs, s’il existe des listes pour ce type de réseau.

## Sur un ordinateur

1. Sur le téléphone, désactivez le Wi-Fi et tout VPN, puis activez le point d’accès (sur un iPhone, **Partage de connexion**). Connectez l’ordinateur au téléphone : il utilise maintenant l’internet mobile.
2. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Savoir pourquoi un site ne s’ouvre pas**.
4. Cliquez sur **Vérifier si seuls les sites autorisés s’ouvrent ici** et lisez le résultat.
   - **« Ce réseau n’a pas de liste de sites autorisés. »** [Un seul bouton](connect.fr.md) suffit.
   - **« Sur ce réseau, seuls les sites autorisés s’ouvrent en ce moment. »** Passez à l’étape 5.
   - **Pas de réponse claire.** Pour l’instant, l’application connaît les sites autorisés de trois pays. Ailleurs, vérifiez vous-même : si votre banque s’ouvre, mais pas `wikipedia.org` ni `github.com`, passez à l’étape 5.
5. Connectez-vous à un autre réseau, par exemple au Wi-Fi de la maison, puis cliquez sur **Se connecter**. L’internet à la maison n’a souvent pas de liste de ce type.
6. Vous n’avez pas d’autre réseau ? Cliquez sur **Se connecter** ici même. L’application essaie les serveurs qu’elle a enregistrés à l’avance.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Le résultat de la vérification de la liste des sites autorisés" width="440">

Vous avez un iPhone et pas d’ordinateur sous la main ? Si le site de votre banque s’ouvre sur le téléphone, mais pas `wikipedia.org` ni `github.com`, cela ressemble à une liste de ce type.

## Préparez-vous tant que l’internet fonctionne

Sur un tel réseau, il n’est plus possible de télécharger quoi que ce soit. L’application sur l’ordinateur enregistre donc des serveurs à l’avance.

1. Cliquez une fois sur **Se connecter** et autorisez les serveurs gratuits avec **Compris, se connecter**.
2. Lancez l’application de temps en temps. Elle renouvelle chaque jour sa réserve, jusqu’à 200 serveurs actifs, et la garde sur votre ordinateur.
3. Donnez aussi cette réserve à un proche : [transmettre l’application sans internet](without-internet.fr.md).

Tant que le réseau fonctionne, personne ne peut savoir lesquels de ces serveurs passeront quand il sera restreint. Certains passeront, parfois aucun.

## Dernière solution : votre propre serveur d’entrée

Vous louez deux serveurs : un à l’étranger et un dans le pays. Cela coûte de l’argent, et chaque adresse qui ne passe pas vous coûte aussi de l’argent. L’hébergeur dans le pays sait qui loue le serveur et peut être tenu d’en informer les autorités. Les règles changent selon le pays : renseignez-vous d’abord. [Voir comment ça marche](own-entry-server.fr.md)

## Si ça n’a pas marché

- **La vérification ne donne pas de réponse claire.** C’est encore courant dans la plupart des pays : vérifiez vous-même comme indiqué plus haut. Sinon, attendez quelques minutes et réessayez ; les restrictions vont et viennent.
- **Ça fonctionnait hier.** La liste change. Réessayez une fois depuis l’autre réseau.
- **Vous voulez seulement appeler ou écrire.** Les appels téléphoniques ordinaires et les SMS n’ont pas besoin d’internet.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
