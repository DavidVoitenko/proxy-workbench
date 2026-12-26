---
layout: guide
lang: fr
title: "Petit bureau, départ d’un collaborateur et profils clients"
description: "Partagez l’accès avec jusqu’à dix personnes, révoquez-le lors d’un départ et séparez les comptes des clients d’agence."
entrance: expert
order: 34
---

# Petit bureau, départ d’un collaborateur et profils clients

[English](small-team.md)

Vous gérez une petite équipe ou une agence et devez inviter jusqu’à dix personnes, couper l’accès quand quelqu’un part et garder les comptes clients séparés.

1. Préparez d’abord des serveurs de confiance. Vérifiez la licence et les règles du lieu de travail ([Puis-je utiliser Proxy Workbench au travail ?](use-at-work.fr.md)). Utilisez [votre propre serveur](own-server.fr.md) ou des proxys payants appartenant à l’équipe, jamais les serveurs gratuits d’inconnus pour des données professionnelles.
2. Invitez jusqu’à dix personnes avec des limites et une date d’expiration. Dans **Internet → Toutes les méthodes et réglages → Pour les utilisateurs avertis → Partager ma connexion**, réglez le nombre d’invités (jusqu’à 20), le trafic quotidien par personne et le nombre de jours (de 1 à 365), vérifiez l’aperçu des ports ouverts et envoyez à chacun sa propre invitation ([Donner accès à d’autres personnes](../vpn/access-for-others.md)). Les sites ouverts par les invités verront votre adresse IP. Pour des abonnements privés par appareil (jusqu’à 32 autorisations actives, de 60 s à 90 jours), utilisez [autorisations par appareil](../vpn/vpn-grants.md). Pour un accès API v1 en lecture seule aux pools ou collections, utilisez [accès équipe](../gateway/team-access.md).
3. Révoquez l’accès quand quelqu’un part. Dans **Partager ma connexion**, cliquez sur **Désactiver** sur la ligne de cette personne pour que tous les autres continuent de travailler (les invités Hysteria 2 peuvent devoir se reconnecter). Pour les abonnements par appareil, ouvrez **Sources → Gérer l’accès aux appareils** et choisissez **Révoquer l’accès** (ou exécutez `vpn-grants revoke`). Pour les clés API, exécutez `team-access revoke --key-id <ID>`.
4. Renouvelez les clés statiques partagées. Révoquer un abonnement empêche les futurs téléchargements, mais ne peut pas supprimer une clé serveur statique déjà enregistrée sur un ancien appareil. Remplacez cette clé sur votre serveur.
5. Séparez les comptes des clients d’agence (avec l’accord du client). Gardez le proxy dédié de chaque client dans **Mes proxys**, ou créez un port TCP local par client dans **Passerelle rotative → Ports des groupes** ([Ports des groupes](../gateway/group-ports.md)).
6. Associez chaque port client à son propre profil de navigateur. Exportez les ports vers l’extension de navigateur ([Groupes de navigateur](../gateway/browser-groups.md)) ou envoyez-les vers des profils distincts avec **Vers un navigateur antidetect** ([Navigateurs antidetect](../gateway/antidetect.md)).

## Si ça n’a pas marché

Si votre fournisseur bloque le partage entrant, envisagez [votre propre serveur](own-server.fr.md). Les ports des groupes sont arrêtés après un redémarrage de l’application, relancez-les donc au besoin. Si un ancien collègue parvient encore à se connecter, vérifiez qu’aucune clé statique séparée n’a été copiée sur son appareil.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
