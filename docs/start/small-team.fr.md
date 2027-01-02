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
2. Pour une équipe de dix personnes au maximum avec une seule adresse IPv4 partagée sur un serveur Linux dédié, lancez la commande équipe étape par étape ([Un serveur Linux sans écran](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Le partage reste désactivé tant que vous n’ajoutez pas `--confirm`. La commande gère jusqu’à trois appareils par personne, affiche les limites de trafic par jour, la vitesse et la date d’expiration, et permet de modifier les limites (`limits`) ou d’afficher un service `systemd` (`service`) sans toucher au système.
3. Si vous préférez partager la connexion depuis votre ordinateur, ouvrez **Internet → Toutes les méthodes et réglages → Pour les utilisateurs avertis → Partager ma connexion**, réglez le nombre d’invités (jusqu’à 20), le trafic quotidien par personne et la durée en jours (de 1 à 365), vérifiez l’aperçu des ports ouverts et envoyez à chacun sa propre invitation ([Donner accès à d’autres personnes](../vpn/access-for-others.md)). Les sites ouverts par les invités verront votre adresse IP. Pour des abonnements privés par appareil (jusqu’à 32 autorisations actives, de 60 s à 90 jours), utilisez [les autorisations par appareil](../vpn/vpn-grants.md). Pour un accès API v1 en lecture seule aux pools ou aux collections, utilisez [l’accès équipe](../gateway/team-access.md).
4. Coupez tout l’accès d’un collègue sur le départ en une seule action. Associez une fois pour toutes les identifiants de ses autorisations d’appareil et de ses clés API invité avec `team bind <member> <id>`. Lors d’un départ, vérifiez d’abord l’aperçu avec `team leave <member>`, puis confirmez avec `team leave <member> --confirm` : cela révoque tous ses appareils sur le serveur, supprime ses anciens fichiers d’invitation privés, révoque les autorisations d’appareil et les clés API invité liées, puis affiche séparément les listes `closed` et `failed`. Pour le partage depuis l’ordinateur, cliquez sur **Désactiver** sur la ligne de cette personne (les invités Hysteria 2 devront peut-être se reconnecter).
5. Utilisez si besoin la connexion avec un compte professionnel (OIDC) pour l’API HTTP. Copiez l’exemple prêt à l’emploi dans [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`) : le conteneur API reste sur un réseau Docker interne uniquement, sans ports publiés, et la désactivation d’un compte professionnel ferme l’accès lors de la vérification `OIDC_COOKIE_REFRESH` suivante (15 minutes par défaut). Cet exemple protège uniquement l’accès HTTP/API ; pour les tunnels VPN, révoquez la personne avec `team leave` ou gérez les appareils via votre propre réseau Headscale/Tailscale ([Utiliser un nœud de sortie Tailscale personnel](../gateway/tailnet-exit.md)).
6. Renouvelez les clés statiques partagées. Révoquer un abonnement empêche les futurs téléchargements, mais ne peut pas supprimer une clé serveur statique déjà enregistrée sur un ancien appareil. Remplacez cette clé sur votre serveur.
7. Séparez les comptes des clients d’agence (avec l’accord du client). Gardez le proxy dédié de chaque client dans **Mes proxys**, ou créez un port TCP local par client dans **Passerelle rotative → Ports des groupes** ([Ports des groupes](../gateway/group-ports.md)).
8. Associez chaque port client à son propre profil de navigateur. Exportez les ports pour l’extension de navigateur ([Groupes de navigateur](../gateway/browser-groups.md)) ou envoyez-les vers des profils distincts avec **Vers un navigateur antidetect** ([Navigateurs antidetect](../gateway/antidetect.md)).

## Si ça n’a pas marché

Si votre fournisseur bloque le partage entrant, envisagez [votre propre serveur](own-server.fr.md). Les ports des groupes sont arrêtés après un redémarrage de l’application : relancez-les donc au besoin. Si un ancien collègue parvient encore à se connecter, vérifiez qu’aucune clé statique séparée n’a été copiée sur son appareil.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
