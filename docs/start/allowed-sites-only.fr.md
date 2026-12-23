---
layout: guide
lang: fr
title: "Seuls quelques sites autorisés s’ouvrent"
description: "Vérifiez si votre réseau n’ouvre que les sites d’une liste autorisée et voyez ce que vous pouvez faire."
entrance: open
order: 9
---

# Seuls quelques sites autorisés s’ouvrent

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Certains réseaux mobiles n’ouvrent que les sites d’une liste approuvée : services publics, banques, quelques grandes entreprises. Rien d’autre ne répond, pas même les clés ordinaires.

**Personne ne peut garantir un moyen de sortir d’un tel réseau, pas même cette application.** Une seule chose compte : le réseau laisse-t-il passer l’adresse du **serveur d’entrée**, le premier serveur par lequel passe votre connexion ? La réponse dépend de l’opérateur et de la région, et elle peut changer en une journée.

**Le bouton qu’il vous faut : Vérifier si seuls les sites autorisés s’ouvrent ici**

## Que vérifier en premier

1. Sur le téléphone, coupez le Wi-Fi et tout VPN, puis activez le point d’accès Wi-Fi dans les réglages (sur un iPhone, **Partage de connexion**). Sur l’ordinateur, choisissez le téléphone dans la liste des réseaux Wi-Fi. L’ordinateur utilise maintenant l’internet mobile.
2. Dans Proxy Workbench, choisissez **Internet ouvert** et cliquez sur **Pourquoi ce site ne s’ouvre-t-il pas ?**
3. Cliquez sur **Vérifier si seuls les sites autorisés s’ouvrent ici** et lisez la réponse.

<!-- screenshot: ../assets/screenshots/open/allowed-check.fr.png | alt: La réponse à la vérification de la liste de sites autorisés -->

- **« Ce réseau n’a pas de liste de sites autorisés ».** Une [clé ordinaire](i-have-a-key.fr.md) suffit.
- **« Sur ce réseau, seuls les sites autorisés s’ouvrent en ce moment ».** Essayez d’abord un autre réseau. L’internet de la maison n’a souvent pas de liste de ce genre. Pas d’autre réseau ? Demandez à la personne qui vous a donné la clé une autre clé, prévue pour les listes de sites autorisés.

Pas d’ordinateur ? Si le site de votre banque s’ouvre sur le téléphone, mais pas `wikipedia.org` ni `github.com`, cela ressemble à une liste de sites autorisés.

## Avant de payer votre propre serveur d’entrée

- **Ce que cela coûte.** Vous payez deux serveurs, un à l’étranger et un dans le pays. Chaque adresse qui ne passe pas coûte aussi de l’argent. Louez à l’heure et fixez-vous une limite.
- **Qui saura qui vous êtes.** L’hébergeur, c’est-à-dire la société qui vous loue le serveur dans le pays, sait qui est son client et peut le dire aux autorités. L’application ne peut pas le cacher. En Russie, les hébergeurs [doivent vérifier l’identité de leurs clients](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/) depuis décembre 2023.
- **Les chances sont peut-être plus faibles qu’avant.** En janvier 2026, [la presse a rapporté](https://kod.ru/vpn-fail-bely-spisok) que beaucoup de ces serveurs avaient cessé de fonctionner. La raison n’a pas été confirmée officiellement.

Vous voulez quand même essayer ? Passez à [Votre propre serveur d’entrée](own-entry-server.fr.md).

## Si ça n’a pas marché

- **La vérification ne donne pas de réponse claire.** Attendez quelques minutes et recommencez. Les restrictions vont et viennent.
- **Hier, ça marchait.** La liste change. Refaites la vérification et essayez encore une fois l’autre réseau.
- **Vous voulez seulement appeler ou écrire.** Les appels téléphoniques ordinaires et les SMS n’ont pas besoin d’internet.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
