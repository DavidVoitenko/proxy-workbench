---
layout: guide
lang: fr
title: "Note à l’attention des enseignants et bibliothécaires"
description: "Installez Proxy Workbench sur un ordinateur partagé sans droits administrateur et expliquez son usage sûr aux visiteurs."
entrance: open
order: 4.9
---

# Note à l’attention des enseignants et bibliothécaires

[English](teachers-and-libraries.md)

Vous gérez des ordinateurs partagés dans une école ou une bibliothèque et souhaitez installer l’application proprement sans droits administrateur, tout en expliquant comment l’utiliser en sécurité.

1. Vérifiez d’abord les règles locales. Consultez le règlement de votre école ou bibliothèque ([Puis-je utiliser Proxy Workbench au travail ?](use-at-work.fr.md), [Sans compte, sans publicité](no-account-no-ads.fr.md)), et demandez à votre administrateur informatique avant de modifier les réglages réseau des postes gérés.
2. Utilisez une copie portable sans droits administrateur. Décompressez l’archive ZIP portable Windows dans un dossier utilisateur accessible en écriture ou lancez l’AppImage Linux ; aucun des deux n’installe de service système ([Mode portable](../program/portable.md)). Vérifiez d’abord l’empreinte SHA-256 ([Avertissements de téléchargement](../program/download-warnings.md)).
3. Donnez à chaque visiteur une session invité distincte. N’enregistrez jamais de mots de passe ni de liens de serveurs personnels sur un poste partagé. Après utilisation, cliquez sur **Se déconnecter**, quittez l’application et fermez la session invité. La [commande de nettoyage](../privacy.md) conserve les réglages, les entrées personnelles, les sauvegardes et les données du navigateur.
4. Partagez trois règles simples. Les serveurs gratuits appartiennent à des inconnus : utilisez-les uniquement pour la lecture libre, jamais pour les mots de passe, la messagerie ou la banque ([Est-ce sûr ?](is-it-safe.fr.md)). Fermez toute page qui affiche une [erreur de certificat](certificate-error.fr.md). Cliquez sur **Se déconnecter** quand vous avez terminé ([Désactiver ou supprimer tout VPN](turn-off-vpn.fr.md)).
5. Aidez les visiteurs à démarrer en toute sécurité sur leurs propres appareils. Montrez la démo intégrée au navigateur sans requêtes réseau, ou transmettez des fichiers vérifiés hors ligne ([Transmettre l’application sans Internet](without-internet.fr.md)).

## Si ça n’a pas marché

Vérifiez les droits d’écriture du dossier et la quarantaine de l’antivirus si un fichier disparaît ([Avertissements de téléchargement](../program/download-warnings.md)). Si le réseau ne laisse passer que quelques sites, consultez [Seuls les sites autorisés s’ouvrent](allowed-sites-only.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
