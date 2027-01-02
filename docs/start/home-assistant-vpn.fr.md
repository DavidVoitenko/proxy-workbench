---
layout: guide
lang: fr
title: "Home Assistant comme proxy VPN"
description: "Créez une application locale Home Assistant et connectez un appareil doté de réglages proxy HTTP ou SOCKS5 à votre propre serveur VLESS."
entrance: open
order: 34.2
---

# Home Assistant comme proxy VPN

[English](home-assistant-vpn.md)

Utilisez cette méthode sur Home Assistant OS avec Supervisor, sur un ordinateur 64 bits Intel, AMD ou ARM. L’appareil ou l’application doit disposer de champs pour un proxy, un nom d’utilisateur et un mot de passe. Seules les requêtes envoyées à ce proxy passent par lui. Les autres applications, le DNS et le trafic UDP peuvent continuer à passer en direct. Si votre téléviseur ne propose que les champs passerelle et DNS, utilisez la [passerelle Linux filaire](home-gateway.fr.md).

Cette application locale utilise la même image de conteneur que la passerelle. Supervisor lui attribue un réseau interne. Elle ne touche ni aux routes ni au DNS de Home Assistant. Le [panneau de surveillance](../automation/home-assistant.md) est une application distincte.

## Installer localement

1. Sur un ordinateur où Proxy Workbench est installé, exécutez la commande suivante dans un dossier où vous pouvez écrire. Choisissez un nouveau nom de dossier.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Copiez tout le dossier, y compris `.dockerignore` et `translations`, dans `/local_apps/pw_home` (anciennement `/addons/pw_home`) sur Home Assistant, par exemple via Samba. Ne mettez aucune clé dans ce dossier.
3. Ouvrez **Paramètres → Applications → Boutique d’applications** (anciennement **Modules complémentaires**). Recherchez les mises à jour dans le menu, trouvez **Proxy Workbench Home** dans les applications locales et choisissez **Installer**. La construction nécessite l’image publiée pour votre version. Consultez les [instructions Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Ouvrez **Configuration**. Dans `server`, collez un lien VLESS personnel avec TLS ou Reality. Définissez `password` avec un nouveau mot de passe aléatoire de 12 à 255 caractères ASCII imprimables sans espace. Protégez l’accès aux réglages et aux sauvegardes : ils contiennent les deux secrets.
5. Sur un réseau domestique de confiance uniquement, réglez le port hôte pour `7890/tcp` sur `7890` s’il est libre. Passez `enabled` à `true`, enregistrez et cliquez sur **Démarrer**. L’application se lance manuellement. À chaque démarrage, elle télécharge le composant VPN dans un nouveau dossier temporaire.

## Connecter une application et vérifier

Choisissez un proxy HTTP ou SOCKS5 dans le client. Indiquez l’adresse locale de Home Assistant, le port choisi, le nom d’utilisateur `workbench` et votre nouveau mot de passe. Avec SOCKS5, activez le DNS distant si cette option existe. Le mot de passe circule sans chiffrement sur le réseau local. Gardez le port fermé vers Internet. Désactivez le retour automatique vers une connexion directe dans le client.

[Vérifiez l’adresse](check-connection.fr.md) dans cette application. Arrêtez l’application Home Assistant et ouvrez une nouvelle page. Si elle s’ouvre, vérifiez que votre client ne bascule pas vers une connexion directe.

## Annuler

Rétablissez les anciens réglages proxy du client. Arrêtez l’application, désactivez `enabled`, effacez le port hôte et enregistrez. Supprimez les secrets ou désinstallez l’application si vous n’en avez plus besoin.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
